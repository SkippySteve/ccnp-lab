"""Load, grade and solve the practice labs. Runs inside the lab VM. Grading only reads the devices."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import textwrap
import time

HERE = Path(__file__).resolve().parent
LAB_DIR = Path(os.environ.get("LAB_DIR", Path.home() / "ospf"))
COPIES = [Path.home() / "ospf", Path.home() / "ospf-2"]
CURRENT = Path("current")
USAGE = """
 ./lab practice up              Deploy the practice topology (about two minutes)
 ./lab practice start NAME      Load a lab. NAME can be its number
 ./lab practice task            Show the current lab again
 ./lab practice hint TASK       Show a hint for one task
 ./lab practice grade           Check your work
 ./lab practice solution        Print the reference configuration
 ./lab practice solve           Apply the reference configuration
 ./lab practice selftest [NAME] Check the labs themselves. This replaces your current work
 ./lab practice copy [stop]     Add a second topology, which makes selftest twice as fast
Work in ./lab r1, ./lab sw1, ./lab pc1, or run your own playbook with ./lab play NAME.yml."""


def labs():
    return sorted((HERE / "labs").glob("*.yml"))


def show_list():
    module = None
    for path in labs():
        # Read by hand so that the desktop does not need PyYAML.
        head = dict(re.findall(r"^(title|module): (.*)$", path.read_text(), re.M))
        if head["module"] != module:
            module = head["module"]
            print(f"\n{module}")
        print(f"  {path.stem:32} {head['title']}")
    print(USAGE)


def find(name):
    if not name:
        if not CURRENT.exists():
            sys.exit("No lab is loaded. Use ./lab practice start NAME.")
        name = CURRENT.read_text().strip()
    found = [p for p in labs() if p.stem == name] or [p for p in labs() if p.stem.split("-")[0] == name.zfill(2)]
    if len(found) != 1:
        sys.exit(f"No lab called {name}. Run ./lab practice to list them.")
    return found[0]


def load(path):
    import yaml
    lab = yaml.safe_load(path.read_text())
    return {"name": path.stem, "links": [], "start": {}, **lab}


def base():
    import yaml
    return yaml.safe_load((HERE / "base.yml").read_text())


# Devices ------------------------------------------------------------------------------------------

class Devices:
    """Routers and switches over pyATS, computers over docker exec."""

    def __init__(self):
        import logging
        from genie.testbed import load as load_testbed
        logging.disable(logging.CRITICAL)
        text = sp.run([sys.executable, HERE / "make_testbed.py"], check=True, stdout=sp.PIPE, text=True)
        self.testbed = load_testbed(text.stdout)
        self.cisco = self.testbed.devices

    def connect(self, names):
        def one(name):
            device = self.cisco[name]
            if not device.is_connected():
                # Without these settings pyATS changes console and terminal lines in the configuration.
                device.connect(log_stdout=False, learn_hostname=False, init_config_commands=[],
                               connection_timeout=20)
        each(one, [n for n in names if n in self.cisco])

    def configure(self, name, text):
        if name not in self.cisco:
            shell(name, text)
            return
        output = self.cisco[name].configure(text, timeout=60, error_pattern=[]).replace("\r", "")
        errors = re.findall(r"^.*\n(?:[ ^]*\n)?% (?:Invalid|Incomplete|Ambiguous|Unrecognized).*$", output, re.M)
        if errors:
            raise RuntimeError(f"{name} rejected configuration:\n" + "\n".join(errors))

    def execute(self, name, command, timeout=30):
        if name not in self.cisco:
            return shell(name, command, check=False)
        return self.cisco[name].execute(command, timeout=timeout, error_pattern=[]).replace("\r", "")

    def confirm(self, name, command):
        from unicon.eal.dialogs import Dialog
        yes = Dialog([[r"(\?|\]|\[confirm\]) ?$", lambda spawn: spawn.sendline(), None, True, False]])
        return self.cisco[name].execute(command, reply=yes, timeout=60, error_pattern=[])


def each(function, items):
    items = list(items)
    with ThreadPoolExecutor(12) as pool:
        return dict(zip(items, pool.map(function, items)))


def topology():
    return re.search(r"^name: (\S+)", (LAB_DIR / "clab.yml").read_text(), re.M).group(1)


def shell(name, command, check=True):
    result = sp.run(["docker", "exec", "-i", f"clab-{topology()}-{name}", "bash", "-c", command],
                    stdout=sp.PIPE, stderr=sp.STDOUT, text=True, timeout=60)
    if check and result.returncode:
        raise RuntimeError(f"{name}: {result.stdout}")
    return result.stdout


def router_base(name, data):
    number = name[1:]
    text = data["routers"].replace("{n}", number)
    for link, (a, a_port, b, b_port) in data["links"].items():
        for router, port in ((a, a_port), (b, b_port)):
            if router == name:
                text += (f"interface {port}\n description Link {link}\n"
                         f" ip address 10.1.{link}.{number} 255.255.255.0\n shutdown\n")
    return text


def prepare(devices):
    """Save the untouched deployment once, then build the base configuration from it."""
    data = base()
    tag = hashlib.sha256((HERE / "base.yml").read_bytes()).hexdigest()[:8]

    def one(name):
        files = devices.execute(name, "dir unix:")
        if f"base-{tag}.cfg" in files:
            return
        if "factory.cfg" in files:
            replace(devices, name, "factory.cfg")
        else:
            devices.confirm(name, "copy running-config unix:factory.cfg")
            if LAB_DIR == COPIES[0]:
                CURRENT.unlink(missing_ok=True)  # new devices, so no lab is loaded any more
        text = router_base(name, data) if name[0] == "r" else data["switches"] + data["devices"][name]
        devices.configure(name, text)
        devices.confirm(name, f"copy running-config unix:base-{tag}.cfg")
    devices.connect(devices.cisco)
    each(one, devices.cisco)
    return data, f"base-{tag}.cfg"


def replace(devices, name, file):
    output = devices.execute(name, f"configure replace unix:{file} force", timeout=90)
    if "Rollback Done" not in output:
        raise RuntimeError(f"{name} could not return to {file}:\n{output}")


def reset_host(name, data):
    host = data["hosts"][name]
    shell(name, f"""pkill freeradius; pkill -f '[s]ervices.py'; pkill -f '[h]ttp.server'; pkill -f '[l]ab-traffic'; pkill tcpdump; pkill ping
rm -f /var/log/lab-services.log /tmp/*.pcap /tmp/*.txt ~/.ssh/known_hosts
ip addr flush dev eth1; ip -6 route flush dev eth1; ip link set eth1 up
ip addr add {host['ip']} dev eth1
ip route replace default via {host['gateway']}""")


def start(lab, devices, save=True, timers=""):
    data, file = prepare(devices)
    if save and CURRENT.exists():
        folder = Path("saved") / f"{CURRENT.read_text().strip()}-{datetime.now():%Y%m%d-%H%M%S}"
        folder.mkdir(parents=True)
        for name, text in each(lambda n: devices.execute(n, "show running-config"), devices.cisco).items():
            (folder / f"{name}.cfg").write_text(text)
        print(f"Your previous work was saved in the VM: ~/practice/{folder}")

    def one(name):
        if name in data["hosts"]:
            reset_host(name, data)
        else:
            replace(devices, name, file)
            used = [data["links"][link] for link in lab["links"]]
            ports = [end[i + 1] for end in used for i in (0, 2) if end[i] == name]
            text = "".join(f"interface {port}\n no shutdown\n" for port in ports)
            text += timers if name[0] == "r" else ""
            text += lab["start"].get(name, "")
            if text:
                devices.configure(name, text)
        if name in data["hosts"] and name in lab["start"]:
            shell(name, lab["start"][name])
    if save:
        CURRENT.unlink(missing_ok=True)
    each(one, [*devices.cisco, *data["hosts"]])
    if save:
        CURRENT.write_text(lab["name"])


def solve(lab, devices):
    devices.connect(lab["solution"])
    for name, text in lab["solution"].items():  # in order, because some labs depend on it
        devices.configure(name, text)


# Checks -------------------------------------------------------------------------------------------

def leaves(data, path):
    """All values at path. '*' matches any key, and /text/ matches keys by regular expression."""
    if not path:
        return [data]
    if not isinstance(data, dict):
        return []
    step, found = str(path[0]), []
    for key, value in data.items():
        pattern = ".*" if step == "*" else step[1:-1] if len(step) > 2 and step[0] == step[-1] == "/" else None
        if str(key) == step if pattern is None else re.fullmatch(pattern, str(key)):
            found += leaves(value, path[1:])
    return found


def listed(value):
    return value if isinstance(value, list) else [value]


def check(item, devices, name):
    """Return None when the check passes, otherwise what was found instead."""
    if "ping" in item:
        wanted = item.get("ok", True)
        if name in devices.cisco:
            vrf = f"vrf {item['vrf']} " if "vrf" in item else ""
            source = f" source {item['source']}" if "source" in item else ""
            text = devices.execute(name, f"ping {vrf}{item['ping']} repeat 3 timeout 1{source}")
            worked = bool(re.search(r"Success rate is (?!0 )", text))
        else:
            text = shell(name, f"ping -c 2 -i 0.3 -W 1 {item['ping']}", check=False)
            worked = bool(re.search(r"[1-9]\d* received", text))
        return None if worked == wanted else f"{item['ping']} is {'reachable' if worked else 'not reachable'}"
    if "parse" in item:
        from genie.metaparser.util.exceptions import SchemaEmptyParserError
        try:
            parsed = devices.cisco[name].parse(item["parse"])
        except SchemaEmptyParserError:
            parsed = {}
        values = leaves(parsed, item["path"])
        good = [v for v in values if "is" not in item or re.fullmatch(str(item["is"]), str(v))]
        if len(good) == item["count"] if "count" in item else good:
            return None
        seen = ", ".join(str(v) if not isinstance(v, dict) else "present" for v in values[:6])
        return f"found {seen or 'nothing'} in {item['parse']}"
    command = item.get("show") or item["run"]
    text = devices.execute(name, command)
    for pattern in listed(item.get("has", [])):
        if not re.search(pattern, text, re.M):
            return f"not found in: {command}"
    for pattern in listed(item.get("lacks", [])):
        match = re.search(pattern, text, re.M)
        if match:
            return f"unexpected in {command}: {match.group().strip()[:80]}"
    return None


def grade(lab, devices, patience):
    """Return one list of problems per task. Retry failures while the network converges."""
    pending = [(number, item, name) for number, task in enumerate(lab["tasks"])
               for item in task["checks"] for name in str(item["at"]).split()]
    devices.connect({name for _, _, name in pending})
    end = time.time() + patience
    while True:
        by_device = {}
        for job in pending:
            by_device.setdefault(job[2], []).append(job)

        def one(name):
            # One session per device, so its checks run in order.
            results = []
            for job in by_device[name]:
                try:
                    results.append((job, check(job[1], devices, name)))
                except Exception as error:  # a broken session or parser is a failed check, not a crash
                    results.append((job, f"check could not run: {type(error).__name__}: {str(error)[:160]}"))
            return results
        failed = [r for results in each(one, by_device).values() for r in results if r[1]]
        if not failed or time.time() > end:
            break
        pending = [job for job, _ in failed]
        time.sleep(3)
    problems = [[] for _ in lab["tasks"]]
    for (number, item, name), found in failed:
        problems[number].append(f"{name}: {item['say']} ({found})")
    return problems


def report(lab, problems):
    color = (lambda code, text: f"\033[{code}m{text}\033[0m") if sys.stdout.isatty() else (lambda _, text: text)
    print(f"\n{lab['name']}: {lab['title']}\n")
    for number, (task, found) in enumerate(zip(lab["tasks"], problems), 1):
        print(color(31, "FAIL") if found else color(32, "PASS"), f"Task {number}. {first_line(task['do'])}")
        for problem in found:
            print("       " + problem)
    passed = problems.count([])
    print(f"\nScore: {passed}/{len(problems)} tasks" + ("  Lab complete." if passed == len(problems) else ""))
    if passed != len(problems):
        print("OSPF needs about 40 seconds to settle after a start or a change, and BGP up to two minutes.\n"
              "If your configuration looks right, wait and grade again.")
    return passed == len(problems)


def first_line(text):
    return textwrap.shorten(text, 88, placeholder=" ...")


def show_task(lab):
    print(f"\n{lab['title']}\n{lab['module']}\n")
    print(textwrap.fill(lab["scenario"].strip(), 96))
    if lab["links"]:
        print("\nLinks in use:")
        links = base()["links"]
        for link in lab["links"]:
            a, a_port, b, b_port = links[link]
            print(f"  {a} {a_port}  <->  {b} {b_port}   10.1.{link}.0/24")
    print("\nTasks:")
    for number, task in enumerate(lab["tasks"], 1):
        print(textwrap.fill(task["do"].strip(), 96, initial_indent=f"  {number}. ", subsequent_indent="     "))
    print("\nWhen you are done: ./lab practice grade")


def show_solution(lab):
    for name, text in lab["solution"].items():
        print(f"\n! ---- {name} ----\n{text.rstrip()}")


FAST = """interface range Ethernet0/1 - 3
 ip ospf hello-interval 1
 ospfv3 hello-interval 1
"""


def selftest(path, devices):
    """Prove that every task fails before the work and passes after the reference solution."""
    lab, began = load(path), time.time()
    # Skip the 40-second OSPF wait. Learners keep the default timers.
    start(lab, devices, save=False, timers="" if lab.get("timers") == "keep" else FAST)
    time.sleep(lab.get("settle", 3))
    before = grade(lab, devices, 0)
    problems = [f"task {n} passes before any work" for n, found in enumerate(before, 1) if not found]
    problems += [p for found in before for p in found if "could not run" in p]
    solve(lab, devices)
    for name, text in lab["solution"].items():
        if "router bgp" in text:
            devices.execute(name, "clear ip bgp *")  # retry sessions now instead of after a minute
    problems += [f"after solution: {p}" for found in grade(lab, devices, 180) for p in found]
    print("ok   " if not problems else "WRONG", lab["name"], f"{time.time() - began:.0f}s", flush=True)
    for problem in problems:
        print("      " + problem, flush=True)
    return not problems


def selftests(names):
    """Share the labs between all running copies of the topology."""
    copies = [folder for folder in COPIES if (folder / "netlab.lock").exists()]
    waiting = [find(name) for name in names] or labs()
    waiting.reverse()
    bad = []

    def worker(folder):
        while waiting:
            path = waiting.pop()
            result = sp.run([sys.executable, __file__, "selftest-one", path.stem], text=True, stdout=sp.PIPE,
                            stderr=sp.STDOUT, env={**os.environ, "LAB_DIR": str(folder)})
            if result.returncode:
                bad.append(path.stem)
            print(result.stdout.rstrip()[-3000:], flush=True)
    each(worker, copies)
    print("\nProblems in: " + ", ".join(sorted(bad)) if bad else "\nAll labs verified")
    return not bad


def main(command="list", *names):
    name = names[0] if names else None
    if command == "list":
        show_list()
    elif command == "task":
        show_task(load(find(name)))
    elif command == "solution":
        show_solution(load(find(name)))
    elif command == "hint":
        tasks = load(find(None))["tasks"]
        if not name or not name.isdigit() or not 1 <= int(name) <= len(tasks):
            sys.exit(f"Usage: ./lab practice hint TASK, where TASK is 1 to {len(tasks)}")
        print(tasks[int(name) - 1]["hint"].strip())
    elif command == "prepare":
        prepare(Devices())
        show_list()
    elif command == "start":
        if not name:
            sys.exit("Usage: ./lab practice start NAME")
        lab = load(find(name))
        start(lab, Devices())
        show_task(lab)
    elif command == "grade":
        lab = load(find(None))
        print("Checking the devices...", flush=True)
        sys.exit(0 if report(lab, grade(lab, Devices(), 8)) else 1)
    elif command == "solve":
        lab = load(find(None))
        solve(lab, Devices())
        print("Applied. Read it with ./lab practice solution, then run ./lab practice grade.")
    elif command == "selftest":
        import fcntl
        lock = open("selftest.lock", "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("Another self-test is running.")
        CURRENT.unlink(missing_ok=True)  # the devices no longer hold the learner's lab
        sys.exit(0 if selftests(names) else 1)
    elif command == "selftest-one":
        try:
            sys.exit(0 if selftest(find(name), Devices()) else 1)
        except Exception as error:
            sys.exit(f"ERROR {name}: {type(error).__name__}: {error}")
    else:
        sys.exit(USAGE)


if __name__ == "__main__":
    main(*sys.argv[1:])
