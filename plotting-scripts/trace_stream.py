"""Read selected top-level keys of a fluid-model trace (.json or .json.gz, as written by process_trace.dump_trace) without
loading the whole file: numeric arrays are parsed line by line into array('d'), other values are json-decoded."""
import gzip, json, re
from array import array

KEY_RE = re.compile(r'^    "([A-Za-z_0-9]+)": ?(.*)$')


def stream(path, want, numeric=()):
    """want: set of key names (exact) or callables key->bool; numeric: keys (or callables) parsed as float arrays."""
    op = gzip.open(path, 'rt') if path.endswith('.gz') else open(path)
    out = {}
    cur = None; buf = None; arr = None
    def wanted(k):
        return any((w(k) if callable(w) else w == k) for w in want)
    def close():
        nonlocal cur, buf, arr
        if cur is None:
            return
        if arr is not None:
            out[cur] = arr
        else:
            txt = ''.join(buf).rstrip().rstrip(',')
            out[cur] = json.loads(txt)
        cur = None; buf = None; arr = None
    with op as fh:
        for line in fh:
            m = KEY_RE.match(line)
            if m:
                close()
                k, rest = m.group(1), m.group(2)
                if wanted(k):
                    cur = k
                    if k in numeric or any(callable(nm) and nm(k) for nm in numeric):
                        arr = array('d')
                        rest = rest.strip()
                        if rest not in ('[', ''):
                            arr = None; buf = [rest + '\n']
                    else:
                        buf = [rest + '\n']
                continue
            if cur is None:
                continue
            if arr is not None:
                s = line.strip().rstrip(',')
                if s in ('[', ']', '],', '', '}'):
                    continue
                arr.append(float(s))
            else:
                buf.append(line)
        if cur is not None and arr is None and buf and buf[-1].strip() == '}':
            buf.pop()
        close()
    return out
