"""Ondata 4, area "suite": quello che è venuto fuori facendo girare TUTTI i test un file alla volta.

  * tests/pg_vero.py: il Postgres di prova va sempre in /tmp (non in $TMPDIR) e riprova fino a 3 volte; prima, con
    TMPDIR in una cartella privata, l'utente postgres non ci entrava e ~2.500 test venivano SALTATI in silenzio;
  * studio.js (microfono galleggiante che si scansa): misura lo scarto attuale, anche a metà della molla;
  * le prove JS: niente internet (prova_estensione.js) e pausa breve fissa nella pagina (prova_prezzi.js);
  * scripts/test_a_lotti.sh: tutta la suite un file alla volta, riassunto, codice d'uscita != 0 se qualcosa fallisce.
Nessun browser e nessun Postgres vero qui: sono controlli veloci."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parent.parent
SCRIPT = RADICE / "scripts" / "test_a_lotti.sh"


# ------------------------------------------------------------------ pg_vero
def test_pg_vero_cartella_in_tmp_anche_con_tmpdir_privato(monkeypatch):
    from tests import pg_vero
    viste = []

    def finta_mkdtemp(prefix="", dir=None, **_):
        viste.append(dir)
        raise OSError("basta così")                   # niente initdb: interessa solo DOVE la crea

    monkeypatch.setattr(pg_vero, "_srv", {})
    monkeypatch.setattr(pg_vero, "_bin", lambda nome: "/bin/true")
    monkeypatch.setattr(pg_vero.shutil, "which", lambda nome: "/bin/true")
    monkeypatch.setattr(pg_vero.tempfile, "mkdtemp", finta_mkdtemp)
    monkeypatch.setenv("TMPDIR", "/root/una/cartella/privata")
    monkeypatch.delenv("PG_VERO_CARTELLA", raising=False)
    with pytest.raises(OSError):
        pg_vero.avvia()
    assert viste == ["/tmp"]


def test_pg_vero_riprova_tre_volte_e_dice_perche(monkeypatch):
    import contextlib
    import io
    from tests import pg_vero
    chiamate = []

    def finto_run(cmd, **_):
        chiamate.append(cmd)
        if "initdb" in " ".join(map(str, cmd)):
            raise subprocess.CalledProcessError(1, cmd, stderr=b"initdb: spazio finito")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(pg_vero, "_srv", {})
    monkeypatch.setattr(pg_vero, "_bin", lambda nome: f"/x/{nome}")
    monkeypatch.setattr(pg_vero.shutil, "which", lambda nome: "/bin/true")
    monkeypatch.setattr(pg_vero.shutil, "chown", lambda *a, **k: None)
    monkeypatch.setattr(pg_vero.subprocess, "run", finto_run)
    base = tempfile.mkdtemp(prefix="o4suite_")
    try:
        monkeypatch.setenv("PG_VERO_CARTELLA", base)
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):        # (niente capsys: gira anche con run_tests.py)
            assert pg_vero.avvia() is None
        assert sum("initdb" in " ".join(map(str, c)) for c in chiamate) == 3
        err = buf.getvalue()
        assert "tentativo 3/3" in err and "spazio finito" in err
        assert os.listdir(base) == []                  # cartelle dei tentativi tolte
    finally:
        shutil.rmtree(base, ignore_errors=True)
        pg_vero._srv.clear()


# ------------------------------------------------------------------ microfono che si scansa
def test_scansa_misura_lo_scarto_attuale_non_quello_di_arrivo():
    js = (RADICE / "dealfinder" / "web" / "static" / "scovo" / "studio.js").read_text(encoding="utf-8")
    i = js.index("function scansa()")
    corpo = js[i:js.index("function scansaPoi", i)]
    assert "getComputedStyle(fab).translate" in corpo
    assert 'String(fab.style.translate || "0 0")' not in corpo


def test_sim_animazioni_aspetta_il_cerchio_fermo():
    js = (RADICE / "tests" / "studio_ondata3_animazioni_sim.js").read_text(encoding="utf-8")
    assert "await fermo(); pos.push(await copre())" in js
    assert "waitForTimeout(520); pos.push" not in js


# ------------------------------------------------------------------ prove JS: niente rete, niente caso
def test_prova_estensione_blocca_internet():
    js = (RADICE / "estensione_chrome" / "prove" / "prova_estensione.js").read_text(encoding="utf-8")
    assert 'ctx.route("**/*"' in js and "nessuna richiesta verso internet vero" in js


def test_prova_prezzi_pausa_breve_fissa():
    js = (RADICE / "estensione_chrome" / "prove" / "prova_prezzi.js").read_text(encoding="utf-8")
    assert "SkovoRitmo.pausaBreve = " in js
    node = shutil.which("node")
    if not node:
        pytest.skip("node non c'è")
    # la riga aggiunta, applicata al vero lib/ritmo.js, dà sempre la pausa minima vera (500 ms)
    riga = next(r for r in js.splitlines() if "SkovoRitmo.pausaBreve = " in r)
    riga = riga[riga.index('"') + 1:riga.rindex('"')]
    prova = (f"const SkovoRitmo = require({str(RADICE / 'estensione_chrome' / 'lib' / 'ritmo.js')!r});"
             f"{riga} const v = [1,2,3,4,5].map(() => SkovoRitmo.pausaBreve()); console.log(JSON.stringify(v));")
    r = subprocess.run([node, "-e", prova], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "[500,500,500,500,500]"


# ------------------------------------------------------------------ lo script a lotti
def test_script_a_lotti_esiste_ed_e_valido():
    assert SCRIPT.exists() and os.access(SCRIPT, os.X_OK)
    r = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    testo = SCRIPT.read_text(encoding="utf-8")
    assert 'for f in tests/test_*.py' in testo             # un file alla volta
    assert 'kill -INT "$srv"' in testo                     # il server delle prove ferma il suo Postgres
    assert "exit 1" in testo and "I 10 FILE PIÙ LENTI" in testo


def test_script_a_lotti_codice_di_uscita():
    """Lo script vero su una copia minima del progetto: un file che passa = 0, uno che fallisce = 1."""
    if not shutil.which("timeout"):
        pytest.skip("timeout non c'è")
    tmp_path = Path(tempfile.mkdtemp(prefix="o4lotti_"))
    try:
        _prova_script(tmp_path)
    finally:
        shutil.rmtree(tmp_path, ignore_errors=True)


def _prova_script(tmp_path: Path):
    for esito, corpo, atteso in (("ok", "def test_a():\n    assert True\n", 0),
                                 ("ko", "def test_a():\n    assert False\n", 1)):
        d = tmp_path / esito
        (d / "scripts").mkdir(parents=True)
        (d / "tests").mkdir()
        shutil.copy(SCRIPT, d / "scripts" / "test_a_lotti.sh")
        (d / "tests" / "__init__.py").write_text("")
        (d / "tests" / "pg_vero.py").write_text("def avvia():\n    return '/tmp'\n")
        (d / "tests" / f"test_finto_{esito}.py").write_text(corpo)
        env = {**os.environ, "SENZA_JS": "1", "TMPDIR": str(tmp_path)}
        r = subprocess.run(["bash", str(d / "scripts" / "test_a_lotti.sh")], cwd=d, capture_output=True, text=True,
                           timeout=300, env=env)
        assert r.returncode == atteso, r.stdout + r.stderr
        assert "== RIASSUNTO: 1 file" in r.stdout
        assert ("PASS" if atteso == 0 else "FAIL") in r.stdout
