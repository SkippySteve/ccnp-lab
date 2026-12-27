# Cisco IOL in Containerlab

This lab runs three Cisco IOS on Linux (IOL) routers in a triangle, with OSPF area 0 on every link. Ansible provisions a Debian 13 QEMU/KVM guest on your desktop. Inside the guest, vrnetlab builds the router image, Containerlab starts the routers and netlab configures them over SSH. No running CML server, nested KVM, physical bridge, desktop Docker service or GPU is needed.

**Image rights** — Cisco licenses its bundled CML images for use within CML. Use the Cisco mode only if your license also permits use in Containerlab. Having the ZIP alone does not establish that permission. No Cisco software or keys are included. See [Cisco's licensing notice](https://developer.cisco.com/docs/modeling-labs/vm-images-for-cml-labs/). The FRRouting mode needs no Cisco software.

## Start on an Arch, CachyOS or Omarchy desktop

Use an x86-64 Linux machine with Python 3.11+, KVM and internet access. Allow 4 vCPUs, 6 GiB memory and a sparse 16 GiB guest disk. Run as your desktop user. If you already ran the earlier FRR project, save your router changes and run its `./lab stop` before starting this one. Unpack this version in a fresh folder to preserve the old project. Both use localhost port 22222.

```bash
sudo pacman -S --needed qemu-system-x86 qemu-img libisoburn libarchive ansible-core openssh curl python unzip
unzip ~/Downloads/ccnp-lab.zip -d ~/ccnp-cisco
cd ~/ccnp-cisco/ccnp-lab
chmod +x lab
./lab doctor
./lab up ~/Downloads/refplat-20260409-fcs-iso.zip
./lab r1
```

On a Debian 13 desktop use `sudo apt install qemu-system-x86 qemu-utils xorriso libarchive-tools ansible-core openssh-client curl python3 unzip` for prerequisites.

**Other input formats** — In place of the ZIP you can pass its extracted ISO or the exact L3 archive named `iol-xe-17-18-02.tar.gz`. The supplemental ISO, IOSv QCOW2, serial variants and IOL-L2 switch images are outside this profile. If only your CML entitlement applies, use `./lab frr` in place of the Cisco up command.

The first run can take a while. The launcher streams the ISO and stages just the L3 archive under .vm on the desktop. It checks the Docker manifest structure. It leaves the original media in place. Ansible copies the router archive into Debian, fetches the checksum-pinned vrnetlab recipe, builds `vrnetlab/cisco_iol:17.18.02` locally and verifies the image exists. Docker downloads public build dependencies from Amazon ECR, GitHub, Go module servers and Debian. It never pushes your local router image. The launcher does not authenticate the supplied Cisco media, so use only trusted originals.

Ansible runs `netlab up` and waits for two FULL neighbors per router, then checks three loopback pings for 100% success. Look for “Baseline verified” in the recap. Open separate terminals and run `./lab r1`, `./lab r2` and `./lab r3` from the project directory. On subsequent starts, `./lab up` reuses the cached media. After staging you can also run `ansible-playbook -i inventory.yml site.yml` directly.

## First exercise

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

## Daily controls

| Desktop command | Effect |
|---|---|
| `./lab up` | Start Cisco IOL with the staged archive. Preserve an already active Cisco topology. |
| `./lab frr` | Start the original FRRouting 10.7.1 topology. FRR uses eth1 and eth2. |
| `./lab status` | Show VM and Docker status. |
| `./lab ssh` | Open a Debian shell in ~/ospf. Inspect clab.yml, hosts.yml and node_files here. |
| `./lab check` | Detect the platform and verify it without changing the routers. |
| `./lab reset` | Discard router changes and redeploy the current platform from desktop YAML. |
| `./lab down` | Remove routers and keep Debian running. Use before switching platforms or replacing media. |
| `./lab stop` | Remove routers and power off Debian. Keep packages, local image and cache. |
| `./lab destroy` | After stopping, type DELETE to erase .vm including the guest, cached router archive and SSH key. |

Save router configurations you need before teardown. Use `./lab down` followed by `./lab frr` or `./lab up` to switch. To replace a cached image, bring the lab down first and pass new media to up. The playbook compares the input SHA-256 and recipe revision when deciding whether to rebuild.

Edit topology.yml for Cisco or topology-frr.yml for FRR. The verifier and console shortcuts assume the supplied router names, addresses and links. Adapt verify-iol.yml or verify-frr.yml for other topologies. For additional Ansible practice, add reverse ping pairs to verify-iol.yml.

## Troubleshooting

- If KVM is unavailable, check `ls -l /dev/kvm`, `id` and `lscpu | grep -i virtualization`. On Ryzen, check firmware SVM. If /dev/kvm requires kvm group access, use `sudo usermod -aG kvm "$USER"` and log back in. To use a different port, change PORT in lab and ansible_port in inventory.yml together while stopped.
- If import fails, verify that the ZIP contains exactly one ISO using `unzip -l`. For a different layout pass the supported router tar.gz directly. Only a successfully checked archive replaces the cached file.
- The first play captures Debian download progress. Check `ls -lh .vm/` and `tail -f .vm/console.log` from another shell. If the build fails, run `./lab ssh` and check `df -h /`, `docker info` and `docker image ls`. Retry with `./lab up`.
- For OSPF problems, check `./lab status`, then `./lab r1`. From the Debian shell inspect `netlab status` and `docker logs clab-ospf-r1`. After an interrupted deploy with a stale lock, use `./lab reset` if you can discard the current router changes.
- The guest uses QEMU user networking with outbound access to destinations reachable from the desktop. Only SSH on 127.0.0.1:22222 is forwarded. The lab account has passwordless sudo and Docker access in Debian. IOL uses Containerlab's default lab credentials. Keep management private. Never commit or share .vm or the image build directory. Do not move the project while the guest runs.

## Validation and references

The ZIP, ISO and tar.gz imports and the vrnetlab recipe were tested with synthetic input and a simulated Docker command. The second build check skipped rebuilding. Ansible syntax, netlab dry runs, generated Cisco interface and OSPF configurations, and both verification paths with simulated responses were tested. A live KVM boot, real Cisco image build and routing convergence still require your machine.

[Containerlab Cisco IOL](https://containerlab.dev/manual/kinds/cisco_iol/) · [Pinned vrnetlab recipe](https://github.com/srl-labs/vrnetlab/tree/2b7ad93ada49f87543a46fead60c6a266eb46d57/cisco/iol) · [netlab](https://netlab.tools/labs/clab/)
