# Contributing to MoukhlijMatExtract

MoukhlijMatExtract (MME) is a professional and academic project, written and maintained by its author, Younes
Moukhlij. **The official version accepts no outside changes:** pull requests are not merged, and only the
author changes the code of this repository and of the package published on PyPI.

## What is welcome

- **Bug reports.** Open a GitHub issue with what you ran, what you expected, what happened, and (if it concerns
  the extraction) a minimal example paper or sentence.
- **Suggestions and questions.** Open an issue, or write to
  [younes.moukhlij@usms.ac.ma](mailto:younes.moukhlij@usms.ac.ma). Anything sensitive goes by e-mail.
- **Citation.** If MME helps your research, cite it as given in [`CITATION.cff`](CITATION.cff).

## Your own copy

The code is licensed under the GNU AGPL-3.0-or-later with the additional terms of [`NOTICE`](NOTICE). You may
run and study it. If you modify a copy, the license and those terms require that you:

- keep `NOTICE`, the copyright notice, the author's name and `CITATION.cff`;
- mark your version clearly as modified, with your name and the date, and never present it as the original
  MoukhlijMatExtract or as made, checked or endorsed by its author;
- not name your version "MoukhlijMatExtract" or "MME";
- share its source code under the same license with anyone you let use it, over a network included.

Results obtained with a modified copy must say that the program was modified.

## Running the tests

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]" && python -m spacy download en_core_web_sm
python -m pytest                                      # or: make test
```

The tests run offline (network calls are faked).
