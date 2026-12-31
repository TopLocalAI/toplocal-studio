"""Model catalogue checks."""


def test_single_file_models_download_only_that_file():
    """Upstream repos gain sibling files (a 0.9 GB multilingual Kokoro); a loose pattern would fetch them too."""
    import re

    from localai_service import catalog

    for model in catalog.MODELS:
        files = model.get("files") or model.get("choices") or []
        if len(files) != 1 or not files[0].endswith(".gguf") or len(model["sources"]) != 1:
            continue
        source = model["sources"][0]
        name = files[0].removeprefix(source["dest"] + "/")
        head, _, tail = name.rpartition("-")
        assert re.search(source["include"], name), model["id"]
        assert not re.search(source["include"], f"{head}-multilingual-{tail}"), model["id"]
