"""Runs on the PC and sends its load to the round display twice a second.

    python pc_stats_sender.py 192.168.1.50      (the address of the display)

It only sends numbers (CPU threads, RAM, GPU load, temperature and watts), only to the address below,
and it opens nothing on the PC. Needs Python with psutil. GPU numbers need an NVIDIA card.
"""
import json, socket, subprocess, sys, threading, time
import psutil

if len(sys.argv) != 2:
    sys.exit("usage: python pc_stats_sender.py <address of the display>")
TARGET = (sys.argv[1], 45360)
gpu = {}


def watch_gpu():
    ask = ["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu,power.draw", "--format=csv,noheader,nounits", "-l", "1"]
    while True:
        try:
            p = subprocess.Popen(ask, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for line in p.stdout:
                try:
                    a, b, c = (float(v) for v in line.split(",")[:3])
                    gpu.update(gpu=a, temp=b, watt=c, at=time.time())
                except ValueError:
                    pass
        except OSError:
            return  # no NVIDIA card
        time.sleep(5)


threading.Thread(target=watch_gpu, daemon=True).start()
out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
psutil.cpu_percent(None, True)
while True:
    time.sleep(.5)
    cores = psutil.cpu_percent(None, True)
    msg = dict(cores=cores, cpu=round(sum(cores) / len(cores), 1), ram=psutil.virtual_memory().percent, gpu_ok=time.time() - gpu.get("at", 0) < 5,
               **{k: gpu.get(k, 0) for k in ("gpu", "temp", "watt")})
    try:
        out.sendto(json.dumps(msg).encode(), TARGET)
    except OSError:
        time.sleep(5)  # network not up
