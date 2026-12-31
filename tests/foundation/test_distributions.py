from iglootools.foundation.distributions import third_party_imports


def test_third_party_imports_maps_requirements_to_import_names() -> None:
    distributions = {
        "yaml": ["PyYAML"],
        "typer": ["typer"],
        "rich": ["rich"],
        "_cffi_backend": ["cffi"],
    }
    requirements = ["pyyaml>=6.0,<7.0", "typer[all]>=0.27", "Rich ; python_version>'3'"]
    assert third_party_imports(requirements, distributions) == ["rich", "typer", "yaml"]
