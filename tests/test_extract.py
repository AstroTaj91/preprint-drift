from conftest import make_pdf
from preprint_drift.extract import (build_record, count_term, find_ai_disclosure, normalise_equation,
                                    parse_abs, parse_pdf, search_form, split_sentences)
from preprint_drift.fetch import RawVersion, VersionInfo


# ---- sentence splitter ------------------------------------------------------
def test_splits_plain_sentences():
    assert split_sentences("We do A. Then we do B! Is it C? Yes.") == [
        "We do A.", "Then we do B!", "Is it C?", "Yes."]


def test_does_not_split_et_al():
    s = "As shown by Smith et al. We confirm the result."
    assert split_sentences(s) == [s]


def test_does_not_split_eq_fig_eg_ie_or_decimals():
    for s in ["The result follows from Eq. 3 and Fig. 2 of the text.",
              "Several effects, e.g. noise, matter here.",
              "The scale, i.e. 3.5 TeV, is fixed."]:
        assert split_sentences(s) == [s]
    two = split_sentences("We see Eq. 3. Next we see 3.5 percent.")
    assert two == ["We see Eq. 3.", "Next we see 3.5 percent."]


def test_does_not_split_inside_inline_math():
    s = "The limit $x. Y$ holds. Next sentence."
    assert split_sentences(s) == ["The limit $x. Y$ holds.", "Next sentence."]


# ---- equations / search form ------------------------------------------------
def test_normalise_equation():
    raw = r"\displaystyle A_{4} = \operatorname{Li}_{2}(x)\,\;\!  \label{eq:a} ."
    assert normalise_equation(raw) == r"A_{4}=\operatorname{Li}_{2}(x)"
    assert normalise_equation(r"x  =  y,") == "x=y"


def test_search_form_and_count_term():
    assert search_form(r"\operatorname{Li}_{2}") == "li_2"
    assert count_term(r"the $\operatorname{Li}_2(x)$ and Li_2 again", "Li_2") == 2
    assert count_term("A Closed  Form here, closed form there", "closed form") == 2
    assert count_term("15 and 5 and 5.5", "5", whole_token=True) == 1
    assert count_term("anything", "") == 0


# ---- AI disclosure ------------------------------------------------------------
def test_ai_disclosure_hits_with_context():
    text = "x " * 80 + "We used GPT-6 Astra and an AI assistant for checks. " + "y " * 80
    hits = find_ai_disclosure(text)
    phrases = [h["phrase"] for h in hits]
    assert "GPT-6 Astra" in phrases and "AI assistant" in phrases
    assert all(len(h["context"]) <= 140 and h["phrase"] in h["context"] for h in hits)


def test_ai_disclosure_patterns_and_no_false_hit():
    for p in ["ChatGPT", "GPT-4", "OpenAI o3", "Claude", "Anthropic", "Gemini", "Copilot", "Llama", "Mistral",
              "DeepSeek", "Grok", "Qwen", "large language model", "LLM", "generative AI", "language models"]:
        assert find_ai_disclosure(f"We thank {p} for help."), p
    assert find_ai_disclosure("Nothing to see: gpt-like tokens, claudette, bardic poetry.") == []


# ---- abs page -------------------------------------------------------------------
def test_parse_abs(web3):
    meta = parse_abs(web3.routes["https://export.arxiv.org/abs/2601.00001v1"][1].decode())
    assert meta["title"] == "Synthetic Toy Model of Graviton Pair Scattering"
    assert meta["abstract"].startswith("We study scattering")
    assert r"$\operatorname{Li}_2$" in meta["abstract"]
    assert meta["comments"] == "12 pages, 3 figures"
    assert "Title:" not in meta["title"] and "Abstract:" not in meta["abstract"]


# ---- HTML route -------------------------------------------------------------------
def test_html_record_v1(records3):
    r = records3[0]
    assert (r.version, r.route) == (1, "html")
    assert r.date.startswith("2026-11-02") and r.size == "100 KB"
    assert len(r.abstract_sentences) == 4
    assert r.headings == ["1 Introduction", "2 Closed-form amplitude", "3 Numerical checks", "4 Conclusion"]
    assert len(r.equations) == 6
    assert r"A_{4}=\operatorname{Li}_{2}(x)+\operatorname{Li}_{2}(1-x)" in r.equations  # label stripped
    assert "M=g^{2}s/t" in r.equations[0]  # \, and \displaystyle removed, trailing dot gone
    assert "must not be counted twice" not in r.text      # LaTeXML abstract block is dropped
    assert count_term(r.text, "Li_2") >= 3                 # math flattened into text
    assert r.ai_disclosure == []
    assert "text" not in r.to_dict() and "text" in r.to_dict(include_text=True)


def test_html_record_v2_acknowledgments_and_ai(records3):
    r = records3[1]
    assert len(r.equations) == 4 and len(r.headings) == 4  # 3 sections + Acknowledgments
    assert r.acknowledgments.startswith("Acknowledgments")
    assert "GPT-6 Astra" in r.acknowledgments
    assert {h["phrase"] for h in r.ai_disclosure} >= {"GPT-6 Astra", "AI assistant"}


# ---- PDF route ----------------------------------------------------------------------
def test_pdf_route_extracts_text_headings_and_ack():
    pdf = make_pdf(["A Toy Paper", "1 Introduction", "We study a thing.", "2 Methods",
                    "Acknowledgments", "We thank GPT-6 Astra for comments."])
    d = parse_pdf(pdf)
    assert "We study a thing." in d["text"]
    assert d["headings"] == ["1 Introduction", "2 Methods"]
    assert d["equations"] == []
    assert "GPT-6 Astra" in d["acknowledgments"]


def test_build_record_pdf_and_corrupt_pdf_degrades(web3):
    abs_html = web3.routes["https://export.arxiv.org/abs/2601.00001v1"][1].decode()
    info = VersionInfo(1, "2026-11-02T12:00:00+00:00", "1 KB")
    ok = build_record(RawVersion(info, abs_html, "pdf", make_pdf(["1 Introduction", "hello world"])))
    assert ok.route == "pdf" and "hello world" in ok.text and ok.equations == []
    bad = build_record(RawVersion(info, abs_html, "pdf", b"%PDF-1.4 not really a pdf"))
    assert bad.route == "abs-only" and bad.text == "" and bad.title
    only = build_record(RawVersion(info, abs_html, "abs-only", None))
    assert only.route == "abs-only" and only.abstract_sentences


def test_claude_shannon_is_not_an_ai_disclosure_but_claude_the_model_is():
    assert find_ai_disclosure("Claude Shannon introduced the entropy of a source in 1948.") == []
    assert find_ai_disclosure("Claude E. Shannon and the Gemini North telescope are cited.") == []
    assert find_ai_disclosure("Parts of the derivation were checked with Claude, a model by Anthropic.")
    assert find_ai_disclosure("We used Claude 3 Opus to draft Section 2.")
    assert find_ai_disclosure("Drafts were prompted with Gemini and Llama 3 models.")
