"""A database read again from its own sentences (reread.py): what is corrected, what is taken out, what stays, and that
the database itself is not touched before the copy is accepted. Offline: the PDFs are made here."""
import csv
import io
import json
import logging
from contextlib import redirect_stdout

import pytest

from mme.extraction import folderlock, reread
from mme.extraction.exporter import read_table
from mme.extraction.pipeline import NaLiXPipeline
from mme.extraction.tests.test_append import make_pdf

SIGMA = "ionic_conductivity_S_cm"


@pytest.fixture
def database(tmp_path):
    pdfs, out = tmp_path / "papers", tmp_path / "db"
    pdfs.mkdir()
    for name, title in (("a.pdf", "First paper on argyrodite conductors"), ("b.pdf", "Second paper on argyrodite conductors"),
                        ("c.pdf", "Third paper on argyrodite conductors")):
        make_pdf(str(pdfs / name), title, doi=f"10.1234/{name[0]}")
    logging.disable(logging.CRITICAL)
    with redirect_stdout(io.StringIO()):
        assert NaLiXPipeline(str(pdfs), str(out)).execute(max_workers=1) == 3
    logging.disable(logging.NOTSET)
    return out


def edit(folder, table, change):
    """The table as an earlier version could have left it: `change` gets its rows and gives the new ones."""
    path = folder / f"{table}.csv"
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    columns, rows = list(rows[0]), change(rows)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, columns)
        writer.writeheader()
        writer.writerows(rows)


def set_cells(**cells):
    """In the rows of a.pdf only."""
    return lambda rows: [{**r, **{k: v for k, v in cells.items() if k in r}} if r["paper_id"] == "a.pdf" else r for r in rows]


def table(folder, name):
    return read_table(str(folder / f"{name}.csv")).to_dict("records")


def changes(folder):
    return {(c["paper_id"], c["table"], c["change"]) for c in table(folder, "reread_changes")}


def test_a_database_of_today_stays_as_it_is(database):
    files = {p.name: p.read_bytes() for p in database.iterdir() if p.is_file() and p.name != folderlock.NAME}
    reread.reread(database)
    copy = database / "reread"
    assert changes(copy) == set()
    for name in ("activation_energy", "ionic_conductivity", "properties", "relations", "materials", "summary"):
        assert table(copy, name) == table(database, name), name
    assert json.loads((copy / "database.json").read_text(encoding="utf-8")) == json.loads((database / "database.json").read_text(encoding="utf-8"))
    assert files == {p.name: p.read_bytes() for p in database.iterdir() if p.is_file() and p.name != folderlock.NAME}


def test_the_doi_of_a_cited_paper_is_replaced_by_the_one_the_file_is_named_after(database):
    name = "10.1021_acs.nanolett.5c02729.pdf"
    for path in database.glob("*.csv"):
        path.write_text(path.read_text(encoding="utf-8-sig").replace("a.pdf", name), encoding="utf-8-sig")
    whole = database / "database.json"
    whole.write_text(whole.read_text(encoding="utf-8").replace("a.pdf", name).replace("10.1234/a", "10.1038/nmat3066"), encoding="utf-8")
    edit(database, "papers", lambda rows: [{**r, "doi": "10.1038/nmat3066", "metadata_basis": "the PDF itself (no OpenAlex work matches it)"}
                                           if r["paper_id"] == name else r for r in rows])
    text = reread.reread(database)
    assert "1 DOIs were corrected" in text
    own = "10.1021/acs.nanolett.5c02729"
    assert {r["paper_id"]: r["doi"] for r in table(database / "reread", "papers")}[name] == own
    copy = json.loads((database / "reread" / "database.json").read_text(encoding="utf-8"))
    assert {p["paper_id"]: p["metadata"]["doi"]["normalized_value"] for p in copy["papers"]}[name] == own


def test_a_value_is_corrected_everywhere(database):
    old, new = "The ionic conductivity of Li6PS5Cl is 3.1(2) × 10−4 S/cm.", 3.1e-4
    edit(database, "ionic_conductivity", set_cells(**{SIGMA: "0.0001"}, raw_value="10−4 S/cm", sentence=old))
    for name in ("properties", "relations"):
        edit(database, name, lambda rows: [{**r, "sentence": old, **{k: "0.0001 S/cm" for k in ("value", "normalized_value") if k in r}}
                                           if (r["paper_id"], r["property_name"]) == ("a.pdf", "Ionic_Conductivity") else r for r in rows])
    reread.reread(database)
    copy = database / "reread"
    row = next(r for r in table(copy, "ionic_conductivity") if r["paper_id"] == "a.pdf")
    assert float(row[SIGMA]) == pytest.approx(new) and row["raw_value"] == "3.1 × 10−4 S/cm"
    assert changes(copy) == {("a.pdf", "ionic_conductivity", "corrected")}
    for name, column in (("properties", "normalized_value"), ("relations", "value")):
        assert [r[column] for r in table(copy, name) if (r["paper_id"], r["property_name"]) == ("a.pdf", "Ionic_Conductivity")] == ["0.00031 S/cm"]


def test_a_value_the_rules_do_not_read_is_taken_out(database):
    edit(database, "ionic_conductivity", set_cells(**{SIGMA: "0.0001"}, raw_value="10−4 S cm−1", sentence="Sample, σ (× 10−4 S cm−1), Ea (eV)"))
    reread.reread(database)
    copy = database / "reread"
    assert [r["paper_id"] for r in table(copy, "ionic_conductivity")] == ["b.pdf", "c.pdf"]
    assert changes(copy) == {("a.pdf", "ionic_conductivity", "taken out")}
    assert next(r for r in table(copy, "summary") if r["paper_id"] == "a.pdf")["n_ionic_conductivity"] == "0"


def test_what_follows_from_a_sentence_is_worked_out_again(database):
    edit(database, "ionic_conductivity", set_cells(material_formula="LiPF6", composition='{"F": 6.0, "Li": 1.0, "P": 1.0}', mobile_ion="Na+", plausibility="in range"))
    edit(database, "activation_energy", set_cells(sentence="The activation energy for the decomposition of Li6PS5Cl is 0.30 eV."))
    reread.reread(database)
    copy = database / "reread"
    sigma = next(r for r in table(copy, "ionic_conductivity") if r["paper_id"] == "a.pdf")
    assert sigma["mobile_ion"] == "Li+" and sigma["plausibility"].startswith("check: it is a salt")
    energy = next(r for r in table(copy, "activation_energy") if r["paper_id"] == "a.pdf")
    assert energy["reported_as"] == "activation energy (of a reaction)" and energy["plausibility"].startswith("check")


def test_an_article_counts_once(database):
    """b.pdf is in every table twice, and c.pdf is a second file of the article of a.pdf."""
    for path in database.glob("*.csv"):
        rows = table(database, path.stem)
        if rows and "paper_id" in rows[0] and path.stem not in ("extraction_status", "extraction_log"):
            edit(database, path.stem, lambda rows: rows + [r for r in rows if r["paper_id"] == "b.pdf"])
    title = table(database, "papers")[0]["title"]
    edit(database, "papers", lambda rows: [{**r, "doi": "10.1234/a", "title": title} if r["paper_id"] == "c.pdf" else r for r in rows])
    reread.reread(database)
    copy = database / "reread"
    assert {r["paper_id"]: r["same_paper_as"] for r in table(copy, "papers")} == {"a.pdf": "NONE", "b.pdf": "NONE", "c.pdf": "a.pdf"}
    for name in ("activation_energy", "ionic_conductivity", "properties", "materials", "summary"):
        found = [r["paper_id"] for r in table(copy, name)]
        assert len(table(copy, "papers")) == 3 and "c.pdf" not in found and found.count("a.pdf") == found.count("b.pdf") > 0, name


def test_the_copy_takes_the_place_of_the_database_when_accepted(database):
    edit(database, "ionic_conductivity", set_cells(plausibility="to be worked out"))
    before = (database / "ionic_conductivity.csv").read_bytes()
    with pytest.raises(FileNotFoundError):
        reread.accept(database)
    reread.reread(database)
    kept = reread.accept(database)
    assert (kept / "ionic_conductivity.csv").read_bytes() == before
    assert {r["plausibility"] for r in table(database, "ionic_conductivity")} == {"in range"}
    assert not (database / "reread").exists() and (database / "database.xlsx").exists() and (database / reread.REPORT).exists()
    assert (database / "data_dictionary.csv").exists()  # what every column holds stays next to the tables
    # Read again later, the report of the first time is kept with the files it is about.
    kept.rename(database / "previous_first")  # both within one second here: the folder is named after the time
    first = (database / reread.REPORT).read_bytes()
    reread.reread(database)
    assert (reread.accept(database) / reread.REPORT).read_bytes() == first


def test_a_database_that_grew_since_is_not_replaced(database):
    reread.reread(database)
    edit(database, "papers", lambda rows: [{**r, "journal": "Another one"} for r in rows])
    with pytest.raises(RuntimeError, match="changed since"):
        reread.accept(database)
    assert not list(database.glob("previous_*"))


def under_its_parent(database, sentence, formula="Li7La3Zr2O12", composition='{"La": 3.0, "Li": 7.0, "O": 12.0, "Zr": 2.0}'):
    """The conductivity of a.pdf as an earlier version stored it: this sentence, and the parent compound as its material."""
    row = next(r for r in table(database, "ionic_conductivity") if r["paper_id"] == "a.pdf")
    old, was = row["sentence"], row["material_formula"]
    cells = {"sentence": sentence, "material_formula": formula, "composition": composition}
    for name in ("ionic_conductivity", "properties", "relations"):
        edit(database, name, lambda rows: [{**r, **{k: v for k, v in cells.items() if k in r}}
                                           if r["paper_id"] == "a.pdf" and r["sentence"] == old else r for r in rows])
    edit(database, "materials", lambda rows: [{**r, "raw_formula": formula, "normalized_formula": formula, "elements": composition}
                                              if r["paper_id"] == "a.pdf" and r["normalized_formula"] == was else r for r in rows])
    whole = database / "database.json"
    papers = json.loads(whole.read_text(encoding="utf-8"))

    def as_before(node):
        if isinstance(node, list):
            return [as_before(n) for n in node]
        if not isinstance(node, dict):
            return node
        node = {k: as_before(v) for k, v in node.items()}
        if node.get("sentence") == old:
            node["sentence"] = sentence
        for key in ("material_formula", "normalized_formula", "raw_formula"):
            if node.get(key) == was:
                node[key] = formula
        return node

    papers["papers"] = [as_before(p) if p["paper_id"] == "a.pdf" else p for p in papers["papers"]]
    whole.write_text(json.dumps(papers, indent=2, ensure_ascii=False), encoding="utf-8")
    return row


def in_json(folder):
    """(where the value stands, its material) of the conductivities of a.pdf in database.json."""
    paper = next(p for p in json.loads((folder / "database.json").read_text(encoding="utf-8"))["papers"] if p["paper_id"] == "a.pdf")
    under = {m["normalized_formula"]: [v["material_formula"] for v in m["properties"] if "S/cm" in v["unit"]] for m in paper["materials"]}
    level = [v["material_formula"] for v in paper["paper_level_properties"]["ELECTROCHEMICAL"]["Ionic_Conductivity"]]
    return under, level, [r["material_formula"] for r in paper["relations"] if r["property_name"] == "Ionic_Conductivity"]


def test_a_value_of_a_doped_sample_leaves_the_parent_compound(database):
    value = table(database, "ionic_conductivity")[0]["raw_value"]
    before = under_its_parent(database, f"The ionic conductivity of LLZO was increased to {value} through Ga doping.")
    ids = {r["material_id"] for r in table(database, "materials") if r["paper_id"] == "a.pdf"}
    reread.reread(database)
    copy, name = database / "reread", "Ga-doped Li7La3Zr2O12"
    row = next(r for r in table(copy, "ionic_conductivity") if r["paper_id"] == "a.pdf")
    assert (row["material_formula"], row[SIGMA]) == (name, before[SIGMA]) and row["material_id"] not in ids
    material = next(r for r in table(copy, "materials") if r["normalized_formula"] == name)
    assert (material["paper_id"], material["material_id"]) == ("a.pdf", row["material_id"])
    assert json.loads(material["elements"]) == json.loads(row["composition"]) == {"La": 3.0, "Li": 7.0, "O": 12.0, "Zr": 2.0}
    for repeated in ("properties", "relations"):
        assert [(r["material_formula"], r["material_id"]) for r in table(copy, repeated) if (r["paper_id"], r["property_name"]) ==
                ("a.pdf", "Ionic_Conductivity")] == [(name, row["material_id"])]
    summary = next(r for r in table(copy, "summary") if r["paper_id"] == "a.pdf")
    assert name in summary["materials"] and name in summary["highlights"] and summary["n_materials"] == str(len(ids) + 1)
    assert next(r for r in table(copy, "papers") if r["paper_id"] == "a.pdf")["n_materials"] == str(len(ids) + 1)
    under, level, relations = in_json(copy)
    assert under[name] == level == relations == [name] and under["Li7La3Zr2O12"] == []
    change, = table(copy, "reread_changes")
    assert (change["change"], change["material_formula"], change["new_material"]) == (reread.RENAMED, "Li7La3Zr2O12", name)


def test_a_sentence_with_a_control_character_is_followed_in_the_json(database):
    value = table(database, "ionic_conductivity")[0]["raw_value"]
    under_its_parent(database, f"The ionic conductivity of LLZO at 25 C was increased to {value} through Ga doping.")
    whole = database / "database.json"  # as the PDF gave it: the tables have none
    whole.write_text(whole.read_text(encoding="utf-8").replace("LLZO at 25 C", "LLZO at 25 \\u0003C"), encoding="utf-8")
    reread.reread(database)
    assert in_json(database / "reread")[1:] == (["Ga-doped Li7La3Zr2O12"], ["Ga-doped Li7La3Zr2O12"])


def test_a_doped_sample_written_as_a_formula_has_its_own_composition(database):
    value = table(database, "ionic_conductivity")[0]["raw_value"]
    under_its_parent(database, f"The garnet was LLZO doped with niobium (Li6.75La3Zr1.75Nb0.25O12) and had an ionic conductivity of {value}.")
    reread.reread(database)
    row = next(r for r in table(database / "reread", "ionic_conductivity") if r["paper_id"] == "a.pdf")
    assert "Nb0.25" in row["material_formula"] and "doped" not in row["material_formula"]
    assert json.loads(row["composition"]) == {"La": 3.0, "Li": 6.75, "Nb": 0.25, "O": 12.0, "Zr": 1.75} and "Nb5+" in row["ionic_radii"]


def test_a_value_of_a_doped_sample_nobody_names_has_no_material(database):
    value = table(database, "ionic_conductivity")[0]["raw_value"]
    under_its_parent(database, f"LLZO reaches a high ionic conductivity of {value} after doping.")
    reread.reread(database)
    copy = database / "reread"
    assert "a.pdf" not in {r["paper_id"] for r in table(copy, "ionic_conductivity")}
    for repeated in ("properties", "relations"):
        assert ("a.pdf", "Ionic_Conductivity") not in {(r["paper_id"], r["property_name"]) for r in table(copy, repeated)}
    row, = table(copy, "unassigned_values")
    assert (row["paper_id"], row["raw_value"], row["property_name"]) == ("a.pdf", value, "Ionic_Conductivity")
    assert row["material_formula"] == "no formula"
    assert "structure: " not in row["basis"]
    under, level, relations = in_json(copy)
    assert under["Li7La3Zr2O12"] == [] and level == ["NONE"] and relations == []
    assert changes(copy) == {("a.pdf", "ionic_conductivity", reread.UNASSIGNED)}
    assert next(r for r in table(copy, "summary") if r["paper_id"] == "a.pdf")["n_ionic_conductivity"] == "0"


def test_a_value_of_the_parent_compound_stays_with_it(database):
    value = table(database, "ionic_conductivity")[0]["raw_value"]
    under_its_parent(database, f"The ionic conductivity of undoped LLZO is {value}, below that of the Ga-doped one.")
    reread.reread(database)
    assert changes(database / "reread") == set()
    assert {r["material_formula"] for r in table(database / "reread", "ionic_conductivity") if r["paper_id"] == "a.pdf"} == {"Li7La3Zr2O12"}


def test_a_value_of_a_composite_with_a_polymer_has_no_material(database):
    value = table(database, "ionic_conductivity")[0]["raw_value"]
    under_its_parent(database, f"The PEO membrane with 10 wt% LLZO filler reached an ionic conductivity of {value}.")
    reread.reread(database)
    copy = database / "reread"
    assert "a.pdf" not in {r["paper_id"] for r in table(copy, "ionic_conductivity")}
    row, = table(copy, "unassigned_values")
    assert (row["paper_id"], row["raw_value"]) == ("a.pdf", value)
    assert changes(copy) == {("a.pdf", "ionic_conductivity", reread.UNASSIGNED)}
    under, level, relations = in_json(copy)
    assert under["Li7La3Zr2O12"] == [] and level == ["NONE"] and relations == []


def test_a_value_goes_to_the_compound_its_sentence_gives_it_for(database):
    value = table(database, "ionic_conductivity")[0]["raw_value"]
    under_its_parent(database, f"Without residual LiBr, Li3YBr6 has an ionic conductivity of {value}.",
                     formula="LiBr", composition='{"Br": 1.0, "Li": 1.0}')
    reread.reread(database)
    copy = database / "reread"
    row = next(r for r in table(copy, "ionic_conductivity") if r["paper_id"] == "a.pdf")
    assert row["material_formula"] == "Li3YBr6" and json.loads(row["composition"]) == {"Br": 6.0, "Li": 3.0, "Y": 1.0}
    material = next(r for r in table(copy, "materials") if r["normalized_formula"] == "Li3YBr6")
    assert (material["paper_id"], material["material_id"]) == ("a.pdf", row["material_id"])
    change, = table(copy, "reread_changes")
    assert (change["change"], change["material_formula"], change["new_material"]) == (reread.ANOTHER, "LiBr", "Li3YBr6")
    under, level, relations = in_json(copy)
    assert under["Li3YBr6"] == level == relations == ["Li3YBr6"] and under["LiBr"] == []


def test_a_value_whose_sentence_cites_its_source_is_cited(database):
    value = table(database, "ionic_conductivity")[0]["raw_value"]
    under_its_parent(database, f"The published conductivities of Li7La3Zr2O12 reach {value}.")
    edit(database, "ionic_conductivity", lambda rows: [{**r, "attribution": "this work"} for r in rows])
    reread.reread(database)
    row = next(r for r in table(database / "reread", "ionic_conductivity") if r["paper_id"] == "a.pdf")
    assert (row["material_formula"], row["attribution"]) == ("Li7La3Zr2O12", "cited")
