import sqlite3

from loss_mit.data.loader import build


def test_double_load_gives_identical_manifest(source, contract_path, tmp_path):
    out = tmp_path / "b"
    build(source, out, contract_path)
    first = (out / "manifest.json").read_bytes()
    build(source, out, contract_path)
    assert (out / "manifest.json").read_bytes() == first
    with sqlite3.connect(out / "case_inputs.db") as c:
        assert c.execute("select count(*), count(distinct case_id) from cases").fetchone() == (220, 220)
