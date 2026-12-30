import glob
import importlib.util
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, *[".."] * 4))


class Say:
    def say(self, text):
        print("  " + text)


def gateway():
    sys.dont_write_bytecode = True
    path = sorted(glob.glob(os.path.join(REPO, "dmrgate_v*.py")))[-1]
    spec = importlib.util.spec_from_file_location("gateway", path)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


def git(folder, *args):
    subprocess.run(["git", "-C", folder, *args], check=True)


def source(work, prog):
    name = os.path.basename(prog["url"])[:-4]
    kept, src = os.path.join(work, "kept", name + "-" + prog["commit"][:12]), os.path.join(work, prog["name"])
    if not os.path.isdir(kept):
        new = kept + ".new"
        shutil.rmtree(new, ignore_errors=True)
        os.makedirs(new)
        git(new, "init", "-q")
        git(new, "fetch", "-q", "--depth", "1", prog["url"], prog["commit"])
        git(new, "checkout", "-q", "FETCH_HEAD")
        os.rename(new, kept)
    shutil.rmtree(src, ignore_errors=True)
    shutil.copytree(kept, src, symlinks=True)
    return src


def build(gate, key, work, out):
    prog = gate.PROGRAMS[key]
    print("== " + prog["name"], flush=True)
    src = source(work, prog)
    for part in prog.get("parts", ()):
        source(work, part)
    folder = os.path.join(src, prog.get("folder") or "")
    if "edits" in prog:
        gate.edit_source(Say(), prog, folder)
    subprocess.run(["make", "-C", folder.rstrip("/"), "--no-print-directory", "-s", "-j%d" % (os.cpu_count() or 1), *prog["make"]],
                   check=True, stderr=subprocess.DEVNULL if "-q" in sys.argv else None)
    os.makedirs(out, exist_ok=True)
    shutil.copy2(os.path.join(folder, prog.get("made", prog["name"])), os.path.join(out, prog["name"]))


def main():
    names = [arg for arg in sys.argv[1:] if arg != "-q"]
    gate = gateway()
    if len(names) < 2 or set(names[2:]) - set(gate.PROGRAMS):
        sys.exit("Usage: build.py WORK_FOLDER BIN_FOLDER [-q] [%s]" % " ".join(gate.PROGRAMS))
    work, out = os.path.abspath(names[0]), os.path.abspath(names[1])
    for key in names[2:] or gate.PROGRAMS:
        build(gate, key, work, out)


if __name__ == "__main__":
    main()
