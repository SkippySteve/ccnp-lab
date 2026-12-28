# CCNP practice lab with Containerlab

Practice OSPF area 0 on three routers connected in a triangle. Start with FRRouting or use Cisco IOS on Linux (IOL) with your own licensed image. The exercise below takes one link down so you can watch OSPF reroute traffic.

Ansible provisions a Debian 13 QEMU/KVM guest. Inside the guest, Containerlab starts the routers and netlab configures them. You don't need Docker on the host, a physical bridge or nested virtualization.

## Quick start with FRRouting

Use an x86-64 Linux host with Python 3.11+, KVM and internet access. Allow 4 vCPUs, 6 GiB of memory and a sparse 16 GiB guest disk. The VM uses localhost port 22222 for SSH. Run the launcher as your regular user.

Install the prerequisites on Arch, CachyOS or Omarchy.

```bash
sudo pacman -S --needed git qemu-system-x86 qemu-img libisoburn libarchive ansible-core openssh curl python unzip
```

On Debian 13, use the following packages.

```bash
sudo apt install git qemu-system-x86 qemu-utils xorriso libarchive-tools ansible-core openssh-client curl python3 unzip
```

Clone the repository and start the lab.

```bash
git clone https://github.com/SkippySteve/ccnp-lab.git
cd ccnp-lab
./lab doctor
./lab frr
./lab r1
```

At the FRRouting prompt, run `show ip ospf neighbor` and `show ip route`. Type `exit` to return to the host.

## Cisco IOL setup

[Cisco's licensing notice](https://developer.cisco.com/docs/modeling-labs/vm-images-for-cml-labs/) restricts use of bundled CML images to CML unless you have separate rights. Use this profile only if your license permits running the image in Containerlab.

If FRRouting is running, save any router changes you need and run `./lab down` before switching. From the project directory, start Cisco IOL with your own media.

```bash
./lab up ~/Downloads/refplat-20260409-fcs-iso.zip
./lab r1
```

You can also pass the extracted ISO or the L3 archive named `iol-xe-17-18-02.tar.gz`. This profile does not support the supplemental ISO, IOSv QCOW2, serial variants or IOL-L2 switch images.

The first run can take a while. The three-router launcher streams the ISO and stages just the L3 archive under .vm on the desktop. It checks the Docker manifest structure. It leaves the original media in place. Ansible copies the router archive into Debian, fetches the checksum-pinned vrnetlab recipe, builds `vrnetlab/cisco_iol:17.18.02` locally and verifies the image exists. Docker downloads public build dependencies from Amazon ECR, GitHub, Go module servers and Debian. It never pushes your local router image. The launcher does not authenticate the supplied Cisco media, so use only trusted originals.

Ansible runs `netlab up` and waits for two FULL neighbors per router, then checks three loopback pings for 100% success. Look for “Baseline verified” in the recap. Open separate terminals and run `./lab r1`, `./lab r2` and `./lab r3` from the project directory. On subsequent starts, `./lab up` reuses the cached media. After staging you can also run `ansible-playbook -i inventory.yml site.yml` directly.

## Five-node Cisco switching lab

The optional [switch topology](topology-switches.yml) keeps the three OSPF links and adds two Cisco IOL-L2 switches. The new LAN runs outside OSPF, so a successful ping across VLAN 10 tests the switched path.

```mermaid
graph TD
  r1 ---|"E0/1 to E0/1"| r2
  r2 ---|"E0/2 to E0/1"| r3
  r1 ---|"E0/2 to E0/2"| r3
  r1 ---|"E0/3 to E0/1"| sw1
  r3 ---|"E0/3 to E0/1"| sw2
  sw1 ---|"E0/2 to E0/2"| sw2
  sw1 ---|"E0/3 to E0/3"| sw2
```

The three router links run OSPF area 0. R1 (192.168.10.1) and R3 (192.168.10.3) connect to access ports in VLAN 10. The two SW1 to SW2 links are separate trunks.

Start with licensed media containing both IOL images. If another topology is running, save your changes first. On Cisco, run `./lab play backup.yml` before `./lab down`. Changing profiles recreates the devices.

```bash
./lab switches ~/Downloads/refplat-20260409-fcs-iso.zip
./lab check
./lab play switches.yml
./lab sw2
```

You can also supply the FCS ISO. If the L3 archive is already cached, use `./lab switches /path/to/ioll2-xe-17-18-02.tar.gz`. On subsequent starts, use `./lab switches` without a path. Use `./lab up` for the original three-router topology after bringing the switch lab down.

On SW2, inspect both trunks and the Rapid PVST+ roles.

```text
show interfaces trunk
show spanning-tree vlan 10
show spanning-tree vlan 20
```

SW1 has the lower bridge priority. Both trunks carry VLANs 10 and 20. VLAN 20 has no endpoints. For a failover exercise, identify the forwarding trunk on SW2, shut it down, then check that the alternate takes over. On R1, run `ping 192.168.10.3 source 192.168.10.1`. Restore the trunk with `no shutdown` before running `./lab check`. Leave Ethernet0/0 alone on all five devices.

## View the topology

Start any of the three topologies first, then open Containerlab's web interface from the desktop.

```bash
./lab gui
./lab gui password
./lab gui stop
```

`./lab gui` opens http://127.0.0.1:3001. On the first visit, keep the prefilled lab host URL and enter any name, the username `lab` and the password from the second command. Then open Labs, expand Running Labs and select `ospf`. Add `--no-browser` to start the interface without opening a page. The first run downloads two container images into Debian.

Each fresh start creates a new password. If your saved host shows Signed out, expand it, select Reconnect and enter the new one. The web page listens only on 127.0.0.1, through an SSH tunnel. The API container can control Docker and see every process in Debian, which gives it root-level access to the VM. Treat the password like VM access. `./lab gui stop` removes both containers and closes the tunnel. `./lab down`, `./lab reset` and `./lab stop` do this too.

To open the Cisco CLI, right-click a device under `ospf` in the Labs list and select Access, then SSH. Log in with Containerlab's default `admin` / `admin`. Attach Shell opens the Linux container around IOS, where IOS commands don't work. For FRRouting, use Attach Shell and run `vtysh`. From the desktop, `./lab r1` opens the CLI directly.

Topology edits made in the GUI don't update the YAML files on your desktop.

To print a Mermaid diagram of the deployed topology, with interface names on each link, run the following command. GitHub renders the output inside a `mermaid` code block.

```bash
./lab graph mermaid
```

## Cisco IOS exercise

| Router | Loopback0 | Ethernet0/1 | Ethernet0/2 |
|---|---|---|---|
| r1 | 10.0.0.1/32 | 10.1.0.1/30 to r2 | 10.1.0.9/30 to r3 |
| r2 | 10.0.0.2/32 | 10.1.0.2/30 to r1 | 10.1.0.5/30 to r3 |
| r3 | 10.0.0.3/32 | 10.1.0.6/30 to r2 | 10.1.0.10/30 to r1 |

Leave Ethernet0/0 for management. On R1 run the following IOS commands.

```text
show ip interface brief
show ip ospf neighbor
show ip route 10.0.0.3
ping 10.0.0.3 source 10.0.0.1
```

The shortest path to R3 should use Ethernet0/2 via 10.1.0.10. Shut this link on R1.

```text
configure terminal
interface Ethernet0/2
 shutdown
end
show ip ospf neighbor
show ip route 10.0.0.3
ping 10.0.0.3 source 10.0.0.1
```

Allow time for OSPF to converge. Check for a route via R2 at 10.1.0.2 on Ethernet0/1. The baseline check expects both neighbors, so it should fail during this experiment even when pings succeed. Restore the interface.

```text
configure terminal
interface Ethernet0/2
 no shutdown
end
exit
```

Back on the desktop, run `./lab check`.

## Run Ansible playbooks from your desktop

Start Cisco IOL with `./lab up` or `./lab switches`. Run these commands in the project directory on your desktop. The first two list the available playbooks and check the live OSPF neighbors and routes.

```bash
./lab play
./lab play verify.yml
./lab play backup.yml
./lab play loopbacks.yml --check --diff --limit r1
```

The last command previews a description on R1's Loopback0. In check mode, `changed=1` means Ansible proposes a change. Review the printed IOS commands. To apply the description and check that a second run would leave it alone, run these commands.

```bash
./lab play loopbacks.yml --limit r1
./lab play loopbacks.yml --check --limit r1
```

Omit `--limit r1` to label all three routers. The playbooks edit running configurations. Redeploying the topology discards those edits.

### Practice OSPF path selection

The supplied topology uses automatic OSPF cost on R1's Ethernet0/2. Preview the change, then raise the cost to 1000 to prefer the path through R2. After convergence, look for 10.0.0.3/32 via 10.1.0.2 in R1's routes.

```bash
./lab play ospf.yml --check --diff
./lab play ospf.yml
./lab play verify.yml --limit r1
./lab play ospf.yml -e operation=restore
./lab check
```

The restore operation removes the explicit cost. If you had set a custom cost before the exercise, reapply that value with `-e ospf_lab_cost=VALUE` instead. The verification playbook expects two FULL neighbors per router, so restore any interfaces shut down during the previous exercise first.

### Backups and custom playbooks

`backup.yml` saves timestamped running configurations in `~/ccnp-backups/` inside Debian. Use `./lab ssh` and `ls -l ~/ccnp-backups` to find them. They can contain credentials. Keep them private. Backups survive a lab reset or stop, but destroying the VM erases them.

Add a trusted `.yml` or `.yaml` file to [automation/playbooks](automation/playbooks) and target `iol` for routers, `ioll2` for switches, or individual hosts such as `r1`. Run it by filename with `./lab play my-playbook.yml --check`. Check mode depends on module support. Review custom tasks before running them.

The launcher sends non-hidden regular files in `automation/{playbooks,group_vars,host_vars,templates,roles}` to a temporary directory over SSH on each run, including Git-ignored files. It skips symlinks. Ansible uses netlab's `~/ospf/hosts.yml` and connection settings inside Debian. Local group and host variables load alongside the playbooks. Reference templates with `{{ playbook_dir }}/../templates/`. The launcher removes the temporary copy on exit. Use non-interactive options and remember that file arguments refer to paths inside Debian.

New automation files stay local until you add them to the allowlist in `.gitignore`. Never commit credentials, backups or generated inventories.

## Practice labs with a grader

The `practice` directory has 49 graded labs for the CCNP ENCOR (350-401) exam. They follow the public module list of the [PingMyNetwork ENCOR course](https://pingmynetwork.com/network/ccnp-encor-350-401), so you can read a lesson there and practise it here. The scenarios, tasks and solutions were written for this project. This project is not connected to PingMyNetwork.

You need the router and switch images. If another topology is running, save your work and run `./lab down` first.

```bash
./lab practice up          # deploy the practice topology, about two minutes
./lab practice             # list the labs
./lab practice start 3     # load a lab and show its tasks
./lab r2                   # do the work
./lab practice grade       # check it
```

The grader logs in with pyATS, reads the live state and says what is wrong:

```
PASS Task 1. Advertise R1's four networks into area 0 as one prefix that covers exactly those four.
FAIL Task 2. Give that summary a fixed cost of 50, whatever the costs inside area 1 are.
       r3: The metric is 60 on R3 (50 plus its own link) (not found in: show ip route 172.16.1.1)
```

It checks results, such as routes, neighbors and pings, wherever it can. Any configuration that gives the right result passes. Grading never changes a device, so run it as often as you like.

`./lab practice hint 2` gives a hint for task 2. `./lab practice solution` prints one possible answer and `./lab practice solve` applies it. Starting a lab replaces the configuration of every device. Your previous configurations are saved in the VM under `~/practice/saved`.

### Work by CLI or with Ansible

The grader does not care how a change was made. To use Ansible, write an ordinary playbook in `automation/playbooks`. This one solves the first task of lab 3:

```yaml
- name: Summarize area 1 on the ABR
  hosts: r2
  gather_facts: false
  tasks:
    - name: Advertise one prefix for R1's networks
      cisco.ios.ios_config:
        parents: router ospf 1
        lines:
          - area 1 range 172.16.0.0 255.255.252.0
```

```bash
./lab play summary.yml
./lab practice grade
```

Use `routers`, `switches` or a device name as `hosts`. PC1, PC2 and SRV are Linux containers. Open them with `./lab pc1`.

### Practice topology

| Link | Ends | Network |
| --- | --- | --- |
| 12, 23, 34, 14, 13, 24 | Every pair of routers R1 to R4 | 10.1.LINK.0/24, host = router number |
| Triangle | SW1, SW2 and SW3, two trunks per pair | VLANs 11 to 14 |
| LANs | R1 and PC1, R2 and PC2, R3 and SRV, R4 | 192.168.ROUTER.0/24, VLANs 11 to 14 |

Each lab turns on only the router links it needs. `Loopback0` is 10.0.0.N on router N. `./lab graph mermaid` prints the exact ports.

### What is not covered

These Cisco IOL images reject the commands for ERSPAN, NETCONF, RESTCONF and MACsec, so those lessons have no lab. SD-WAN, SD-Access, Catalyst Center, wireless, stateful switchover, next-generation firewalls and the Python and API lessons are theory here.

### Add or change a lab

A lab is one YAML file in `practice/labs` with a start configuration, tasks, checks and a solution. After an edit, run `./lab practice selftest NAME`. It proves that every task fails before the work and passes after the solution. Run it without a name to test all labs. `./lab practice copy` adds a second topology in the same VM, which halves the time and uses about 1.6 GB of its memory. `./lab practice copy stop` removes it. A self-test replaces the running lab, so save your work first.

## Test the network with pyATS

[pyATS](https://developer.cisco.com/docs/pyats/) is Cisco's Python test framework. It logs in to the devices, turns `show` output into structured data and checks it. Use Ansible to change the network and pyATS to prove what changed.

Start a Cisco topology first. `./lab pyats` passes its arguments to the standard `pyats` command inside Debian. The first use installs pyATS there and needs about 700 MB.

```bash
./lab pyats run job tests/baseline_job.py --testbed-file testbed.yml --no-mail
./lab pyats parse "show ip ospf neighbor" --testbed-file testbed.yml --devices r1
```

The first command runs [tests/baseline.py](tests/baseline.py), which checks OSPF neighbors, loopback pings and, on the five-node lab, spanning tree and VLAN 10. The second prints one command's output as JSON.

To see exactly what a change did, take a snapshot before and after it.

```bash
./lab pyats learn ospf --testbed-file testbed.yml --devices r1 --output before
./lab play ospf.yml
./lab pyats learn ospf --testbed-file testbed.yml --devices r1 --output after
./lab pyats diff before after
./lab ssh
cat ~/pyats/diff_ospf_iosxe_r1_ops.txt
```

The diff file shows the Ethernet0/2 cost changing from 10 to 1000. Exit Debian, then run `./lab play ospf.yml -e operation=restore` to undo the change.

Commands run in `~/pyats` inside Debian. Each run replaces `~/pyats/tests` with the Python files in your desktop `tests` directory, and rebuilds `testbed.yml` from the running lab. Edit tests on the desktop. Snapshots stay in `~/pyats` until you destroy the VM. They can contain device details, so keep them private. New test files stay out of Git until you add them to `.gitignore`.

## Daily controls

| Desktop command | Effect |
|---|---|
| `./lab up` | Start Cisco IOL with the staged archive. Preserve an already active Cisco topology. |
| `./lab switches` | Start the three routers and two switches using cached images. |
| `./lab sw1`, `./lab sw2` | Open a switch console. |
| `./lab frr` | Start the original FRRouting 10.7.1 topology. FRR uses eth1 and eth2. |
| `./lab status` | Show VM and Docker status. |
| `./lab ssh` | Open a Debian shell in ~/ospf. Inspect clab.yml, hosts.yml and node_files here. |
| `./lab play` | List Cisco playbooks. Append a filename and Ansible options to run one. |
| `./lab practice` | List the graded CCNP labs and their commands. |
| `./lab pyats` | Show pyATS examples. Append standard pyats arguments to run them. |
| `./lab gui` | Open Containerlab's web interface. Append `password` or `stop` to manage it. |
| `./lab graph mermaid` | Print the deployed topology as a Mermaid diagram. |
| `./lab check` | Detect the platform and verify it without changing the routers. |
| `./lab reset` | Discard device changes and redeploy the current platform from desktop YAML. |
| `./lab down` | Remove devices and keep Debian running. Use before switching platforms or replacing media. |
| `./lab stop` | Remove devices and power off Debian. Keep packages, local image and cache. |
| `./lab destroy` | After stopping, type DELETE to erase .vm including the guest, cached router archive and SSH key. |

Save device configurations you need before teardown. Use `./lab down` followed by `./lab frr`, `./lab up` or `./lab switches` to switch. To replace a cached image, bring the lab down first and pass new media to up. The playbook compares the input SHA-256 and recipe revision when deciding whether to rebuild.

Edit topology.yml for routers, topology-switches.yml for the five-node lab or topology-frr.yml for FRR. The verifier and console shortcuts assume the supplied router names, addresses and links. Adapt verify-iol.yml or verify-frr.yml for other topologies. For additional Ansible practice, add reverse ping pairs to verify-iol.yml.

## Troubleshooting

- If KVM is unavailable, check `ls -l /dev/kvm`, `id` and `lscpu | grep -i virtualization`. On Ryzen, check firmware SVM. If /dev/kvm requires kvm group access, use `sudo usermod -aG kvm "$USER"` and log back in. To use a different port, change PORT in lab and ansible_port in inventory.yml together while stopped.
- If import fails, verify that the ZIP contains exactly one ISO using `unzip -l`. For a different layout pass the supported router tar.gz directly. Only a successfully checked archive replaces the cached file.
- The first play captures Debian download progress. Check `ls -lh .vm/` and `tail -f .vm/console.log` from another shell. If the build fails, run `./lab ssh` and check `df -h /`, `docker info` and `docker image ls`. Retry with `./lab up`.
- On a systemd desktop, the VM runs as a user service, so closing the terminal or agent session that started it leaves the lab running. If the VM fails to start, run `journalctl --user -n 20`. Logging out can still stop it. Run `./lab stop` first.
- For OSPF problems, check `./lab status`, then `./lab r1`. From the Debian shell inspect `netlab status` and `docker logs clab-ospf-r1`. After an interrupted deploy with a stale lock, use `./lab reset` if you can discard the current router changes.
- The guest uses QEMU user networking with outbound access to destinations reachable from the desktop. Only SSH on 127.0.0.1:22222 is forwarded. The lab account has passwordless sudo and Docker access in Debian. IOL uses Containerlab's default lab credentials. Keep management private. Never commit or share .vm or the image build directory. Do not move the project while the guest runs.

## Validation and references

Both FRRouting 10.7.1 and Cisco IOL 17.18.02 passed live tests in a Debian 13 KVM guest. Each router formed two FULL OSPF adjacencies, and all three loopback ping checks passed. On Cisco R1, the route to 10.0.0.3/32 used 10.1.0.10 on Ethernet0/2.

The five-node Cisco lab used local L3 and IOL-L2 tar.gz archives. SW1 was the root for VLANs 10 and 20, and SW2 blocked one redundant trunk per VLAN. R1 reached R3 across VLAN 10. ZIP and ISO imports were tested with synthetic media.

[Containerlab Cisco IOL](https://containerlab.dev/manual/kinds/cisco_iol/) · [Pinned vrnetlab recipe](https://github.com/srl-labs/vrnetlab/tree/2b7ad93ada49f87543a46fead60c6a266eb46d57/cisco/iol) · [netlab](https://netlab.tools/labs/clab/)

## License

The project's original scripts, Ansible playbooks, topology files and documentation are available under the [MIT License](LICENSE).

This repository contains no Cisco software, router images or license keys. The MIT License grants no rights to Cisco software or trademarks. You are responsible for obtaining permission to use any images you supply. Third-party tools retain their own licenses.
