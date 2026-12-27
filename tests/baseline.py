"""Check the lab's starting state. Each check reads parsed output instead of raw CLI text."""
from pyats import aetest

ROUTERS = {"r1": "10.0.0.1", "r2": "10.0.0.2", "r3": "10.0.0.3"}


class CommonSetup(aetest.CommonSetup):
    @aetest.subsection
    def connect(self, testbed):
        testbed.connect(log_stdout=False)

    @aetest.subsection
    def skip_missing_devices(self, testbed):
        if "sw1" not in testbed.devices:
            aetest.skip.affix(section=Switching, reason="This topology has no switches.")


class Ospf(aetest.Testcase):
    @aetest.test
    def neighbors_are_full(self, testbed, steps):
        for name in ROUTERS:
            with steps.start(f"{name} has two FULL neighbors", continue_=True) as step:
                parsed = testbed.devices[name].parse("show ip ospf neighbor")
                states = [neighbor["state"]
                          for interface in parsed["interfaces"].values()
                          for neighbor in interface["neighbors"].values()]
                if len(states) != 2 or not all(state.startswith("FULL") for state in states):
                    step.failed(f"Neighbor states: {states}")

    @aetest.test
    def loopbacks_are_reachable(self, testbed, steps):
        for name, source in ROUTERS.items():
            for target in ROUTERS.values():
                if target == source:
                    continue
                with steps.start(f"{name} pings {target}", continue_=True):
                    testbed.devices[name].ping(target, source=source)


class Switching(aetest.Testcase):
    @aetest.test
    def spanning_tree_roles(self, testbed, steps):
        sw1, sw2 = (testbed.devices[name].parse("show spanning-tree")["rapid_pvst"]["vlans"]
                    for name in ("sw1", "sw2"))
        # The parser uses integer VLAN keys. They only look like strings in ./lab pyats parse output.
        for vlan in (10, 20):
            with steps.start(f"SW1 is the root for VLAN {vlan}", continue_=True) as step:
                if sw1[vlan]["root"]["address"] != sw1[vlan]["bridge"]["address"]:
                    step.failed(f"Root is {sw1[vlan]['root']['address']}")
            with steps.start(f"SW2 blocks one trunk for VLAN {vlan}", continue_=True) as step:
                roles = [sw2[vlan]["interfaces"].get(port, {}).get("role")
                         for port in ("Ethernet0/2", "Ethernet0/3")]
                if sorted(map(str, roles)) != ["alternate", "root"]:
                    step.failed(f"Trunk roles: {roles}")

    @aetest.test
    def vlan_10_forwards(self, testbed):
        testbed.devices["r1"].ping("192.168.10.3", source="192.168.10.1")


class CommonCleanup(aetest.CommonCleanup):
    @aetest.subsection
    def disconnect(self, testbed):
        testbed.disconnect()
