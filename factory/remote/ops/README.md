# Node maintenance scripts

Run as root on a cluster node. They change the node itself, not the lab, so read them first.

| Script | What it does | Undo |
|---|---|---|
| `move-containerd-to-home.sh check\|switch\|cleanup` | Moves `/var/lib/containerd` from the 70 GB root volume to `/home/k8s-data/containerd` and bind-mounts it back at the same path (`/etc/fstab`). `switch` stops every container of the node for about three minutes. The old tree stays on root until `cleanup`. | Header of the script |
| `kubelet-image-gc.sh` | Starts image cleanup at 70 % of the image volume instead of 85 %, which is also the eviction point. Restarts only the kubelet. | `config.yaml.bak-20261225` beside the kubelet config |

Before a `switch` on the master, create `/srv/lab/hold` on cloud_s1: new `lab run` and `lab build`
calls then wait instead of failing while the API server and the registry are away. Remove the
file afterwards. For a worker, cordon it and list it in `/srv/lab/avoid-nodes` until its lab runs
have ended.

State on 2026-12-25: done on all three nodes (master 02:36, k8s-worker2 03:12, k8s-worker1 04:41); see `factory/plans/archive/STATUS-202612.md`, note "04:45. Storage".
