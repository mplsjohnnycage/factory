"""Agent Replay: reproduce a real interrupted patch and test exact recovery."""
from pathlib import Path
import hashlib, json, os, subprocess, sys, tempfile

ORIGINAL = "def format_total(cents):\n    return f'${cents // 100}'\n"
PATCHED = "def format_total(cents):\n    return f'${cents // 100}.{cents % 100:02d}'\n"
TEST = """from app import format_total
assert format_total(1234) == '$12.34'
assert format_total(105) == '$1.05'
assert format_total(0) == '$0.00'
print('3 assertions passed')
"""
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path, value):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as temp:
        json.dump(value, temp, indent=2); temp.flush(); os.fsync(temp.fileno())
    os.replace(temp.name, path)
def run_tests(root):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    p = subprocess.run([sys.executable,'-B','test_receipt.py'],cwd=root,env=env,capture_output=True,text=True)
    return {"exit":p.returncode,"stdout":p.stdout.strip()}
def main():
    mode, directory = sys.argv[1:]
    root = Path(directory).resolve()
    receipt = root/'receipt.json'
    if mode == 'interrupt':
        root.mkdir(parents=True,exist_ok=False)
        (root/'app.py').write_text(ORIGINAL)
        (root/'test_receipt.py').write_text(TEST)
        baseline = run_tests(root)
        assert baseline['exit'] != 0
        (root/'app.py').write_text(PATCHED)
        record = {"status":"checkpointed","issue":"Invoice total drops cents","baseline":baseline,
                  "files":{n:sha(root/n) for n in ('app.py','test_receipt.py')}}
        save(receipt,record)
        print('Baseline failed. Patch saved. Worker exits before verification.',flush=True)
        os._exit(75)
    if mode != 'resume':
        raise SystemExit('Use interrupt or resume')
    record = json.loads(receipt.read_text())
    for name in ('app.py','test_receipt.py'):
        if sha(root/name) != record['files'][name]:
            raise SystemExit('Refusing to resume: checkpoint contents changed.')
    if record['status'] == 'checkpointed':
        result = run_tests(root)
        record['verification'] = result
        record['status'] = 'verified' if result['exit'] == 0 else 'failed'
        save(receipt,record)
    print(json.dumps(record,indent=2))
    return record.get('verification',{}).get('exit',1)
if __name__=='__main__':
    sys.exit(main())
