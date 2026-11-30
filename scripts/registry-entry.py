import argparse
import hashlib
import json
import tomllib
from pathlib import Path
from zipfile import ZipFile

parser = argparse.ArgumentParser(description="Add a released package to the community registry.")
parser.add_argument("package", type=Path)
parser.add_argument("registry", type=Path)
parser.add_argument("--tag", required=True)
args = parser.parse_args()

with ZipFile(args.package) as archive:
    manifest = tomllib.loads(archive.read("plugin.toml").decode())
    signature = json.loads(archive.read("SIGNATURE.json"))
plugin_id = manifest["id"]
version = manifest["version"]
if plugin_id != "faysou.parquet-viewer" or args.tag != f"v{version}":
    parser.error("expected faysou.parquet-viewer and a tag matching its version")
publisher = tomllib.loads((args.registry / "publishers/faysou.toml").read_text())
if signature["publisher"] != "faysou" or signature["key"] not in publisher["keys"]:
    parser.error("package must be signed with a registered faysou key")

repository = "https://github.com/faysou/openidea-parquet-plugin"
entry = {
    "version": version,
    "package": f"{repository}/releases/download/{args.tag}/{plugin_id}-{version}.oiplugin",
    "sha256": hashlib.sha256(args.package.read_bytes()).hexdigest(),
}
path = args.registry / "plugins" / f"{plugin_id}.toml"
text = path.read_text() if path.exists() else f'repository = "{repository}"\n'
existing = tomllib.loads(text)
if existing["repository"] != repository:
    parser.error("registry entry points to another repository")
previous = next((v for v in existing.get("versions", []) if v["version"] == version), None)
if previous is not None:
    if previous != entry:
        parser.error("this version is already registered with different package details")
else:
    text = text.rstrip() + "\n\n[[versions]]\n"
    text += "".join(f"{key} = {json.dumps(value)}\n" for key, value in entry.items())
    path.write_text(text)
