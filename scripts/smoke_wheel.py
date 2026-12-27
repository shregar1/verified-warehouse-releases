"""After a wheel install, run with python -I scripts/smoke_wheel.py."""

from importlib.metadata import distribution
from pathlib import Path

import migrations
import production
from mcp_server import sign_in
from scripts import agent_key


def main() -> None:
    wheel = distribution("verified-warehouse")
    # main imports production by name in a release, so the wheel must carry it.
    for module in (production, sign_in, agent_key):
        path = module.__name__.replace(".", "/") + ".py"
        if Path(module.__file__).resolve() != Path(wheel.locate_file(path)).resolve():
            raise RuntimeError(f"{path} did not come from the installed package")
    if "0001_middleware_logs.sql" not in migrations._scripts():
        raise RuntimeError("A required migration is missing from the wheel")
    html = sign_in.SignInPage.template.render(title="Warehouse", request="", error="wheel check")
    if "wheel check" not in html:
        raise RuntimeError("MCP could not render its packaged sign-in page")
    print(
        "Installed wheel loaded the production factory, SQL migrations and the agent script, "
        "and rendered the MCP sign-in page."
    )


if __name__ == "__main__":
    main()
