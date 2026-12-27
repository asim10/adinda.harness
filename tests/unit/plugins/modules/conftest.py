# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import importlib.util
import json
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest

from ansible.module_utils.basic import AnsibleModule

MODULES_DIR = Path(__file__).resolve().parents[4] / 'plugins' / 'modules'


class ModuleExit(BaseException):
    """Raised in place of SystemExit by the patched exit_json / fail_json."""

    def __init__(self, failed, result):
        super().__init__(result)
        self.failed = failed
        self.result = result


def _exit_json(self, **kwargs):
    kwargs.setdefault('changed', False)
    raise ModuleExit(False, kwargs)


def _fail_json(self, msg, **kwargs):
    kwargs['msg'] = msg
    kwargs['failed'] = True
    raise ModuleExit(True, kwargs)


@contextmanager
def _patched_args(args):
    """Provide module arguments across ansible-core versions."""
    try:
        from ansible.module_utils.testing import patch_module_args
    except ImportError:
        patch_module_args = None

    if patch_module_args is not None:
        with patch_module_args(args):
            yield
        return

    from ansible.module_utils import basic
    from ansible.module_utils.common.text.converters import to_bytes

    previous = getattr(basic, '_ANSIBLE_ARGS', None)
    basic._ANSIBLE_ARGS = to_bytes(json.dumps({'ANSIBLE_MODULE_ARGS': args}))
    try:
        yield
    finally:
        basic._ANSIBLE_ARGS = previous


class FakeResponse(object):
    """Minimal stand-in for the object returned by open_url."""

    def __init__(self, payload):
        self._body = payload if isinstance(payload, bytes) else json.dumps(payload).encode('utf-8')

    def read(self):
        return self._body


class FakeClock(object):
    """Deterministic replacement for the time module used by polling code."""

    def __init__(self):
        self.now = 0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def load_module():
    """Load a module from plugins/modules by file name, independent of collection path."""
    def _load(name):
        spec = importlib.util.spec_from_file_location('harness_under_test_' + name, MODULES_DIR / (name + '.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    return _load


@pytest.fixture
def run_module():
    """Run mod.run_module() with args; return (failed, result)."""
    def _run(mod, args):
        with _patched_args(args), patch.multiple(AnsibleModule, exit_json=_exit_json, fail_json=_fail_json):
            with pytest.raises(ModuleExit) as exc:
                mod.run_module()
        return exc.value.failed, exc.value.result
    return _run


@pytest.fixture
def response():
    return FakeResponse


@pytest.fixture
def clock():
    return FakeClock()
