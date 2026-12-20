"""Single-line edits in release 0.13.4. Witnesses are not part of upstream tests."""
from typing import NamedTuple


class Case(NamedTuple):
    key: str
    line: int
    original: str
    replacement: str
    witness: str


CASES = (
    Case("V1", 2140, "return self.dict.keys()", "return data.keys()",
         "assert list(m.keys()) == ['a']"),
    Case("V2", 2967, "value = value.utctimetuple()", "value = val.utctimetuple()",
         "assert b.http_date(datetime(1970, 1, 1)) == b.http_date(0)"),
    Case("V3", 3130, "path += '/<%s>' % arg", "path += '/<%s>' % argument",
         "assert len(list(b.yieldroutes(sample))) == 2"),
    Case("L1", 2134, "return self.dict[key][-1]", "return self.dict[key][0]",
         "m['a'] = 2; assert m['a'] == 2"),
    Case("L2", 3143, "if shift == 0: return script_name, path_info",
         "if shift == 1: return script_name, path_info",
         "assert b.path_shift('', '/a/b', 1) == ('/a', '/b')"),
    Case("L3", 2193, "return type(val) if type else val", "return val",
         "assert m.get('a', type=str) == '1'"),
    Case("T1", 2122, "return len(self.dict)", "return len(self.dict) + '1'",
         "assert len(m) == 1"),
    Case("T2", 2208, "return self.dict.get(key) or []", "return self.dict.get(key) or ()",
         "assert m.getall('z') == []"),
    Case("T3", 3159, "new_script_name = '/' + '/'.join(scriptlist)",
         "new_script_name = '/' + len(scriptlist)",
         "assert b.path_shift('', '/a/b', 1) == ('/a', '/b')"),
    Case("A1", 2122, "return len(self.dict)", "return len(self.dict, 0)",
         "assert len(m) == 1"),
    Case("A2", 2137, "self.append(key, value)", "self.append(key)",
         "m['a'] = 2; assert m['a'] == 2"),
    Case("A3", 2970, "value = value.timetuple()", "value = value.timetuple(1)",
         "assert b.http_date(date(1970, 1, 1)) == b.http_date(0)"),
)


def mutate(source, case):
    lines = source.splitlines(keepends=True)
    index = case.line - 1
    if index >= len(lines) or lines[index].strip() != case.original:
        raise ValueError(f"{case.key}: expected release 0.13.4 at line {case.line}")
    lines[index] = lines[index].replace(case.original, case.replacement)
    return "".join(lines)
