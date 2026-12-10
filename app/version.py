"""Версията на програмата. При build в CI (build.yml) версията от тага се
записва в app/_version.py (не е в git); при пускане от изходния код - "dev"."""

try:
    from app._version import VERSION
except ImportError:
    VERSION = "dev"
