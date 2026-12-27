# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function
__metaclass__ = type

from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest

EXECUTION_ID = 'k2Jd8sLwQXyZ0aBcDeFgHi'

BASE_ARGS = {
    'apikey': 'secret-token',
    'account_identifier': 'acc1',
    'org_identifier': 'default',
    'project_identifier': 'proj1',
    'execution_id': EXECUTION_ID,
}


@pytest.fixture
def mod(load_module, clock):
    module = load_module('pipeline_execution_info')
    with patch.object(module, 'time', clock):
        yield module


@pytest.fixture
def api(mod):
    """Patch open_url; tests assign api.side_effect to a list of responses/exceptions."""
    with patch.object(mod, 'open_url') as mocked:
        yield mocked


def args(**extra):
    merged = dict(BASE_ARGS)
    merged.update(extra)
    return merged


def summary_response(response, status, **extra):
    summary = {'name': 'deploy_app', 'status': status}
    summary.update(extra)
    return response({'status': 'SUCCESS', 'data': {'pipelineExecutionSummary': summary}})


def test_missing_required_arguments_fails(mod, run_module, api):
    failed, result = run_module(mod, {'apikey': 'x'})

    assert failed
    assert 'missing required arguments' in result['msg']
    api.assert_not_called()


def test_already_finished_returns_immediately(mod, run_module, api, response, clock):
    api.side_effect = [summary_response(response, 'Success', runSequence=12)]

    failed, result = run_module(mod, args())

    assert not failed
    assert result['changed'] is False
    assert result['status'] == 'Success'
    assert result['finished'] is True
    assert result['polls'] == 1
    assert result['execution_id'] == EXECUTION_ID
    assert result['response']['runSequence'] == 12
    assert clock.sleeps == []


def test_request_url_headers_and_method(mod, run_module, api, response):
    api.side_effect = [summary_response(response, 'Success')]

    run_module(mod, args())

    api.assert_called_once()
    call = api.call_args
    parsed = urlparse(call.args[0])
    assert call.kwargs['method'] == 'GET'
    assert call.kwargs['headers']['x-api-key'] == 'secret-token'
    assert parsed.netloc == 'app.harness.io'
    assert parsed.path == '/gateway/pipeline/api/pipelines/execution/v2/' + EXECUTION_ID
    assert parse_qs(parsed.query) == {
        'accountIdentifier': ['acc1'],
        'orgIdentifier': ['default'],
        'projectIdentifier': ['proj1'],
    }


def test_custom_base_url_and_execution_id_is_quoted(mod, run_module, api, response):
    api.side_effect = [summary_response(response, 'Success')]

    run_module(mod, args(base_url='https://harness.example.com/gateway/', execution_id='a/b c'))

    parsed = urlparse(api.call_args.args[0])
    assert parsed.netloc == 'harness.example.com'
    assert parsed.path == '/gateway/pipeline/api/pipelines/execution/v2/a%2Fb%20c'


def test_polls_until_terminal_status(mod, run_module, api, response, clock):
    api.side_effect = [
        summary_response(response, 'Running'),
        summary_response(response, 'Running'),
        summary_response(response, 'Success'),
    ]

    failed, result = run_module(mod, args(interval=5, timeout=100))

    assert not failed
    assert result['status'] == 'Success'
    assert result['polls'] == 3
    assert clock.sleeps == [5, 5]
    assert result['elapsed'] == 10


@pytest.mark.parametrize('status', ['Success', 'SUCCESS', 'success', 'IgnoreFailed'])
def test_ok_statuses_succeed_case_insensitively(mod, run_module, api, response, status):
    api.side_effect = [summary_response(response, status)]

    failed, result = run_module(mod, args())

    assert not failed
    assert result['finished'] is True
    assert result['status'] == status


@pytest.mark.parametrize('status', [
    'Failed', 'Aborted', 'Expired', 'Errored', 'ApprovalRejected', 'FreezeFailed', 'AbortedByFreeze',
])
def test_failing_terminal_status_fails_module(mod, run_module, api, response, status):
    api.side_effect = [summary_response(response, status)]

    failed, result = run_module(mod, args())

    assert failed
    assert status in result['msg']
    assert result['status'] == status
    assert result['finished'] is True
    assert result['changed'] is False


def test_fail_on_status_false_returns_failed_status(mod, run_module, api, response):
    api.side_effect = [summary_response(response, 'Failed')]

    failed, result = run_module(mod, args(fail_on_status=False))

    assert not failed
    assert result['status'] == 'Failed'
    assert result['finished'] is True


def test_wait_false_returns_current_status_once(mod, run_module, api, response, clock):
    api.side_effect = [summary_response(response, 'Running')]

    failed, result = run_module(mod, args(wait=False))

    assert not failed
    assert result['status'] == 'Running'
    assert result['finished'] is False
    assert result['polls'] == 1
    assert clock.sleeps == []


def test_timeout_fails_with_last_status(mod, run_module, api, response, clock):
    api.side_effect = lambda *a, **kw: summary_response(response, 'Running')

    failed, result = run_module(mod, args(timeout=30, interval=10))

    assert failed
    assert 'Timed out after 30s' in result['msg']
    assert 'Running' in result['msg']
    assert result['status'] == 'Running'
    assert result['finished'] is False
    assert result['polls'] == 4
    assert clock.now == 30


def test_transient_errors_are_tolerated(mod, run_module, api, response, clock):
    api.side_effect = [
        Exception('HTTP Error 503'),
        Exception('HTTP Error 503'),
        summary_response(response, 'Success'),
    ]

    failed, result = run_module(mod, args(max_errors=3))

    assert not failed
    assert result['status'] == 'Success'
    assert result['polls'] == 3
    assert len(clock.sleeps) == 2


def test_error_counter_resets_after_success(mod, run_module, api, response):
    api.side_effect = [
        Exception('boom'),
        summary_response(response, 'Running'),
        Exception('boom'),
        Exception('boom'),
        summary_response(response, 'Success'),
    ]

    failed, result = run_module(mod, args(max_errors=3, timeout=1000))

    assert not failed
    assert result['status'] == 'Success'
    assert result['polls'] == 5


def test_consecutive_errors_fail(mod, run_module, api):
    api.side_effect = Exception('HTTP Error 401: Unauthorized')

    failed, result = run_module(mod, args(max_errors=3))

    assert failed
    assert '3 consecutive errors' in result['msg']
    assert '401' in result['msg']
    assert result['polls'] == 3
    assert result['execution_id'] == EXECUTION_ID


def test_response_without_summary_counts_as_error(mod, run_module, api, response):
    api.side_effect = lambda *a, **kw: response({'status': 'SUCCESS', 'data': {}})

    failed, result = run_module(mod, args(max_errors=2))

    assert failed
    assert 'pipelineExecutionSummary' in result['msg']
    assert result['polls'] == 2


def test_non_json_response_counts_as_error(mod, run_module, api, response):
    api.side_effect = lambda *a, **kw: response(b'<html>bad gateway</html>')

    failed, result = run_module(mod, args(max_errors=1))

    assert failed
    assert 'consecutive errors' in result['msg']


@pytest.mark.parametrize('bad', [{'interval': 0}, {'timeout': -1}, {'max_errors': 0}])
def test_invalid_numeric_parameters_fail(mod, run_module, api, bad):
    failed, result = run_module(mod, args(**bad))

    assert failed
    assert 'timeout must be >= 0' in result['msg']
    api.assert_not_called()


def test_runs_normally_in_check_mode(mod, run_module, api, response):
    api.side_effect = [summary_response(response, 'Success')]

    failed, result = run_module(mod, args(_ansible_check_mode=True))

    assert not failed
    assert result['status'] == 'Success'
    api.assert_called_once()
