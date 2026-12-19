# Getting Started

This guide will help you get started with the AIBS Informatics Core library.

## Installation

### Using pip

```bash
pip install aibs-informatics-core
```

### Using uv

```bash
uv add aibs-informatics-core
```

### Pre-releases

Ahead of some releases, a pre-release such as `1.2.0a1` (alpha), `1.2.0b1` (beta) or `1.2.0rc1` (release candidate) is published to PyPI for early testing.
pip and uv never pick a pre-release unless you ask for one, so the commands above always install the newest final release.
To try a pre-release:

```bash
# A specific pre-release
pip install aibs-informatics-core==1.2.0a1

# The newest version, pre-releases included
pip install --pre --upgrade aibs-informatics-core
uv add --prerelease allow --upgrade-package aibs-informatics-core aibs-informatics-core
```

Without `--upgrade` (pip) or `--upgrade-package` (uv), an installed or locked final release is kept, because it already satisfies the requirement.

In a uv project, the following in `pyproject.toml` allows pre-releases for every resolve:

```toml
[tool.uv]
prerelease = "allow"
```

An existing `uv.lock` keeps its version until you run `uv lock --upgrade-package aibs-informatics-core`.

Pre-releases have no versioned docs of their own; the `dev` docs follow `main`.
Pin a final release for anything you depend on.

## Basic Concepts

### Environment Namespacing

The `EnvBase` class provides a way to create isolated namespaces for your resources:

```python
from aibs_informatics_core.env import EnvBase

# Create an environment namespace
env = EnvBase('dev-myproject')

# Generate prefixed resource names
resource_name = env.prefixed('my_resource', 'blue')
print(resource_name)  # 'dev-myproject-my_resource-blue'
```

### Data Models

Create type-safe data models using the provided base classes:

```python
from aibs_informatics_core.models.base import PydanticBaseModel

class MyModel(PydanticBaseModel):
    name: str
    value: int

# Serialize/deserialize
model = MyModel(name="test", value=42)
json_str = model.to_json()
restored = MyModel.from_json(json_str)
```

### Executors

Create task executors with automatic input/output validation:

```python
from aibs_informatics_core.executors import BaseExecutor

class MyExecutor(BaseExecutor):
    def handle(self, request):
        # Process the request
        return {"result": "success"}
```

## Next Steps

- Explore the [API Reference](../api/index.md) for detailed documentation
- Check the [Configuration Guide](configuration.md) for advanced setup options
- See the [Developer Guide](../developer/index.md) for contribution guidelines
