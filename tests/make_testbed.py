"""Print a pyATS testbed built from the inventory netlab generated for the running lab."""
import json
import os
from pathlib import Path
import sys

import yaml

LAB = Path(os.environ.get("LAB_DIR", Path.home() / "ospf"))
ROLES = {"iol": "router", "ioll2": "switch"}

inventory = yaml.safe_load((LAB / "hosts.yml").read_text())
devices = {}
for group, role in ROLES.items():
    hosts = (inventory.get(group) or {}).get("hosts") or {}
    if not hosts:
        continue
    login = json.loads((LAB / "group_vars" / group / "topology.json").read_text())
    for name, values in hosts.items():
        devices[name] = {
            "os": "iosxe",
            "type": role,
            "credentials": {
                "default": {"username": login["ansible_user"], "password": login["ansible_ssh_pass"]},
                "enable": {"password": login["ansible_become_password"]},
            },
            # Lab devices get new host keys on every deployment, so there is nothing stable to verify.
            "connections": {"cli": {"protocol": "ssh", "ip": values["ansible_host"], "ssh_options":
                                    "-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null",
                                    # pyATS otherwise sleeps ten seconds per device when it disconnects.
                                    "settings": {"GRACEFUL_DISCONNECT_WAIT_SEC": 0,
                                                 "POST_DISCONNECT_WAIT_SEC": 0}}},
        }
if not devices:
    sys.exit("pyATS needs a running Cisco topology. Start one with ./lab up or ./lab switches.")
yaml.safe_dump({"testbed": {"name": "ccnp-lab"}, "devices": devices}, sys.stdout, sort_keys=False)
