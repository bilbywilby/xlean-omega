# Examples & Sample DAG Template

Sample DAG definitions and usage patterns for `xlean-omega`.

## Sample DAG (`sample_hello_dag.py`)

```python
from datetime import datetime, timezone


def run() -> dict:
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


if __name__ == "__main__":
    print(run())
```
