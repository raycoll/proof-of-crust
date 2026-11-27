"""Regression tests for the managed Opening Bell lifecycle."""
from contextlib import redirect_stdout
from types import SimpleNamespace
from io import StringIO
import gzip
import json
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest import TestCase, main, mock

from importlib.util import module_from_spec, spec_from_loader
from importlib.machinery import SourceFileLoader
loader = SourceFileLoader("fairctl", str(Path(__file__).resolve().parents[1] / "scripts/fairctl"))
fair = module_from_spec(spec_from_loader("fairctl", loader))
loader.exec_module(fair)
RUN = "pie-aaaaaaaaaa"


class RecoveryTests(TestCase):
    def test_discovery_finds_expired_run_before_tag_index_catches_up(self):
        expiry = "2020-01-01T00:00:00Z"
        volume = {"Tags": [{"Key": "lab", "Value": "nlb-mtls"},
                           {"Key": "FairRun", "Value": RUN},
                           {"Key": "lab-expires-at", "Value": expiry}]}
        with (mock.patch.object(fair, "discover_stacks", return_value=[(RUN, expiry)]),
              mock.patch.object(fair, "tagged_resources", return_value=[]),
              mock.patch.object(fair, "ec2_resources", return_value=[
                  ("AWS::EC2::Volume", "vol-example", volume)]),
              redirect_stdout(StringIO()) as stdout):
            fair.discover()
            self.assertEqual(stdout.getvalue(), f"{RUN}  {expiry}  expired\n")

    def test_diagnostic_flow_log_must_be_absent_before_ignoring_its_index_record(self):
        account = "123456789012"
        item = {"ResourceARN": f"arn:aws:ec2:us-west-2:{account}:vpc-flow-log/fl-0123",
                "Tags": [{"Key": "Purpose", "Value": "one-run-flow-diagnostic"}]}
        with (mock.patch.dict(fair.os.environ, {"AWS_REGION": "us-west-2", "PIEPASS_PIN_ACCOUNT": account}),
              mock.patch.object(fair, "aws", side_effect=[{"FlowLogs": [{}]}, {"FlowLogs": []}]) as aws):
            self.assertFalse(fair.stale_diagnostic_flow_log(item))
            self.assertTrue(fair.stale_diagnostic_flow_log(item))
            aws.assert_called_with("ec2", "describe-flow-logs", "--flow-log-ids", "fl-0123")

    def test_discovery_ignores_an_index_only_run_after_native_absence(self):
        entry = {"Tags": [{"Key": "lab", "Value": "nlb-mtls"},
                          {"Key": "FairRun", "Value": RUN},
                          {"Key": "lab-expires-at", "Value": "2099-01-01T00:00:00Z"}]}
        with (mock.patch.object(fair, "discover_stacks", return_value=[]),
              mock.patch.object(fair, "tagged_resources", return_value=[entry]),
              mock.patch.object(fair, "ec2_resources", return_value=[]),
              mock.patch.object(fair, "remaining_resources", return_value=[]) as native,
              redirect_stdout(StringIO()) as stdout):
            fair.discover()
            native.assert_called_once_with(RUN)
            self.assertEqual(stdout.getvalue(), "No tagged Pie runs discovered.\n")

    def test_foreign_ownership_fails_before_cleanup(self):
        fake = {"Stacks": [{"Tags": [{"Key": "lab", "Value": "another-lab"}]}]}
        with mock.patch.object(fair, "aws", return_value=fake), mock.patch.object(fair.subprocess, "run") as delete:
            with self.assertRaisesRegex(RuntimeError, "ownership"):
                fair.recover(RUN, "us-west-2")
            delete.assert_not_called()

    def test_recovery_rebuilds_missing_state_and_observes_retries(self):
        cert = {"CertificateArn": "certificate-from-aws"}
        resources = {("AWS::EC2::Volume", "vol-example")}
        calls = []
        def inspect_helper(args, *, env, **_kwargs):
            calls.append(args)
            if len(calls) == 1:
                raise subprocess.CalledProcessError(75, args)
            state = Path(env["PIEPASS_STATE"])
            self.assertEqual((state / "fair").read_text(), RUN)
            self.assertEqual((state / "region").read_text(), "us-west-2")
            self.assertEqual((state / "recovered-0-arn").read_text(), cert["CertificateArn"])
            self.assertEqual(env["PIEPASS_RECOVERY"], "true")
        with (mock.patch.object(fair, "stacks", return_value=[]),
              mock.patch.object(fair, "certificates", return_value=[cert]),
              mock.patch.object(fair, "physical_resources", return_value=resources),
              mock.patch.object(fair, "ec2_resources", return_value=[]),
              mock.patch.object(fair, "named_elb_resources", return_value=[]),
              mock.patch.object(fair, "remove_detached_volumes"),
              mock.patch.object(fair, "remove_stackless_elb"),
              mock.patch.object(fair, "terminate_stackless_instances"),
              mock.patch.object(fair, "remove_stackless_bucket"),
              mock.patch.object(fair, "read_inventory", return_value=set()),
              mock.patch.object(fair, "save_inventory") as saved,
              mock.patch.object(fair, "verify", side_effect=[False, True]) as verify,
              mock.patch.object(fair.time, "sleep"),
              mock.patch.object(fair.subprocess, "run", side_effect=inspect_helper)):
            self.assertTrue(fair.recover(RUN, "us-west-2"))
            saved.assert_called_once_with(RUN, resources)
            self.assertEqual(verify.call_count, 2)
            self.assertEqual(len(calls), 2)

    def test_stackless_nlb_checks_every_listener_before_deletion(self):
        owned = [{"Key": "lab", "Value": "nlb-mtls"},
                 {"Key": "FairRun", "Value": RUN},
                 {"Key": "lab-expires-at", "Value": "2026-01-01T00:00:00Z"}]
        result = {"Listeners": [{"ListenerArn": "foreign-listener", "MutualAuthentication": {"Mode": "verify"}}]}
        with (mock.patch.object(fair, "stacks", return_value=[]),
              mock.patch.object(fair, "named_elb_resources", return_value=[
                  ("AWS::ElasticLoadBalancingV2::LoadBalancer", "load-balancer")]),
              mock.patch.object(fair, "elb_tags", return_value=[]),
              mock.patch.object(fair, "aws", return_value=result) as aws):
            with self.assertRaisesRegex(RuntimeError, "ownership"):
                fair.remove_stackless_elb(RUN)
            aws.assert_called_once()
            aws.reset_mock()
            fair.elb_tags.return_value = owned
            fair.remove_stackless_elb(RUN)
            self.assertIn(mock.call("elbv2", "delete-load-balancer",
                                    "--load-balancer-arn", "load-balancer"), aws.call_args_list)
            actions = [call.args[1] for call in aws.call_args_list]
            self.assertLess(actions.index("modify-listener"), actions.index("delete-listener"))
            self.assertLess(actions.index("delete-listener"), actions.index("delete-load-balancer"))

    def test_stackless_instance_keeps_other_stack_intact(self):
        kind = "AWS::EC2::Instance"
        identity = [{"Key": "lab", "Value": "nlb-mtls"}, {"Key": "FairRun", "Value": RUN},
                    {"Key": "lab-expires-at", "Value": "2026-01-01T00:00:00Z"}]
        instance = {"State": {"Name": "running"}, "Tags": identity}
        foreign = {**instance, "Tags": [*identity,
                   {"Key": "aws:cloudformation:stack-name", "Value": "another-stack"}]}
        with (mock.patch.object(fair, "stacks", return_value=[]),
              mock.patch.object(fair, "ec2_resources", return_value=[(kind, "i-example", instance)]),
              mock.patch.object(fair, "native", side_effect=[
                  [{"Instances": [foreign]}], [{"Instances": [instance]}]]),
              mock.patch.object(fair, "aws") as aws):
            with self.assertRaisesRegex(RuntimeError, "another stack"):
                fair.terminate_stackless_instances(RUN)
            aws.assert_not_called()
            fair.terminate_stackless_instances(RUN)
            self.assertEqual(aws.call_args.args, ("ec2", "terminate-instances", "--instance-ids", "i-example"))

    def test_detached_volume_requires_native_ownership(self):
        kind = "AWS::EC2::Volume"
        volume = {"State": "available", "Attachments": [], "Tags": [
            {"Key": "lab", "Value": "nlb-mtls"}, {"Key": "FairRun", "Value": RUN},
            {"Key": "lab-expires-at", "Value": "2026-01-01T00:00:00Z"}]}
        foreign = {**volume, "Tags": [{"Key": "lab", "Value": "another-lab"}]}
        with (mock.patch.object(fair, "stacks", return_value=[]),
              mock.patch.object(fair, "ec2_resources", return_value=[(kind, "vol-example", volume)]),
              mock.patch.object(fair, "native", side_effect=[[foreign], [volume]]),
              mock.patch.object(fair, "aws") as aws):
            with self.assertRaisesRegex(RuntimeError, "ownership"):
                fair.remove_detached_volumes(RUN)
            aws.assert_not_called()
            fair.remove_detached_volumes(RUN)
            self.assertEqual(aws.call_args.args, ("ec2", "delete-volume", "--volume-id", "vol-example"))

    def test_stackless_bucket_keeps_unexpected_objects_intact(self):
        labels = [{"Key": "lab", "Value": "nlb-mtls"},
                  {"Key": "FairRun", "Value": RUN},
                  {"Key": "lab-expires-at", "Value": "2026-01-01T00:00:00Z"}]
        replies = [{"TagSet": labels}, {}, {"TagSet": labels}, {}, None, None]
        with (mock.patch.object(fair, "stacks", return_value=[]),
              mock.patch.object(fair, "run_bucket", return_value="bundles"),
              mock.patch.object(fair, "bucket_owner", return_value=("--expected-bucket-owner", "123456789012")),
              mock.patch.object(fair, "bucket_contents", side_effect=[
                  {"Contents": [{"Key": "unexpected"}]}, {"Contents": [{"Key": "bakery.pem"}]}]),
              mock.patch.object(fair, "aws", side_effect=replies) as aws):
            with self.assertRaisesRegex(RuntimeError, "unexpected data"):
                fair.remove_stackless_bucket(RUN)
            self.assertFalse(any(call.args[1].startswith("delete") for call in aws.call_args_list))
            fair.remove_stackless_bucket(RUN)
            self.assertEqual([call.args[1] for call in aws.call_args_list[-2:]],
                             ["delete-object", "delete-bucket"])

    def test_stale_tag_clears_only_after_the_recorded_resource_is_absent(self):
        volume = {("AWS::EC2::Volume", "vol-example")}
        indexed = [{"ResourceARN": "arn:aws:ec2:us-west-2:" + "123456789012" + ":volume/vol-example",
                    "Tags": [{"Key": "lab", "Value": "nlb-mtls"},
                             {"Key": "FairRun", "Value": RUN},
                             {"Key": "lab-expires-at", "Value": "2026-01-01T00:00:00Z"}]}]
        with (mock.patch.object(fair, "stacks", return_value=[]),
              mock.patch.object(fair, "certificates", return_value=[]),
              mock.patch.object(fair, "named_elb_resources", return_value=[]),
              mock.patch.object(fair, "tagged_resources", return_value=indexed),
              mock.patch.object(fair, "ec2_resources", return_value=[]),
              mock.patch.object(fair, "run_bucket", return_value="bundles"),
              mock.patch.object(fair, "bucket_contents", return_value=None),
              mock.patch.dict(fair.os.environ, {"AWS_REGION": "us-west-2", "PIEPASS_PIN_ACCOUNT": "123456789012"}),
              mock.patch.object(fair, "read_inventory", side_effect=[set(), volume]),
              mock.patch.object(fair, "native", return_value=None),
              mock.patch.object(sys, "stderr", StringIO()), redirect_stdout(StringIO())):
            self.assertFalse(fair.verify(RUN))
            self.assertTrue(fair.verify(RUN))

    def test_independent_inventory_reports_a_remaining_volume_or_denied_check(self):
        volume = {("AWS::EC2::Volume", "vol-example")}
        with (mock.patch.object(fair, "stacks", return_value=[]),
              mock.patch.object(fair, "certificates", return_value=[]),
              mock.patch.object(fair, "tagged_resources", return_value=[]),
              mock.patch.object(fair, "ec2_resources", return_value=[]),
              mock.patch.object(fair, "named_elb_resources", return_value=[]),
              mock.patch.object(fair, "read_inventory", return_value=volume),
              mock.patch.object(fair, "run_bucket", return_value="bundles"),
              mock.patch.object(fair, "bucket_contents", return_value=None),
              mock.patch.dict(fair.os.environ, {"AWS_REGION": "us-west-2", "PIEPASS_PIN_ACCOUNT": "123456789012"}),
              mock.patch.object(fair, "native", side_effect=[[{"VolumeId": "vol-example"}], None,
                                                            RuntimeError("AccessDenied")]),
              mock.patch.object(sys, "stderr", StringIO()), redirect_stdout(StringIO())):
            self.assertFalse(fair.verify(RUN))
            self.assertIn("vol-example", sys.stderr.getvalue())
            self.assertTrue(fair.verify(RUN))
            with self.assertRaisesRegex(RuntimeError, "AccessDenied"):
                fair.verify(RUN)


class OpeningTests(TestCase):
    def test_full_presentation_uses_one_run_and_closes_log_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "aws"
            args = SimpleNamespace(account="123456789012", region="us-west-2", command="present",
                                   visitor_cidr="192.0.2.1/32", piepass="piepass")
            commands = []
            def launch(command, deadline):
                commands.append(command)
                if command[1] == "infra":
                    state.mkdir()
                    (state / "run.json").write_text(json.dumps(
                        {"account": args.account, "region": args.region, "fair": RUN}))
                return 0
            with (mock.patch.object(fair, "STATE", state),
                  mock.patch.object(fair, "Path", side_effect=lambda path: root / Path(path).name),
                  mock.patch.object(fair, "preflight"),
                  mock.patch.object(fair, "child", side_effect=launch),
                  mock.patch.object(fair, "presentation_logs") as logs,
                  mock.patch.object(fair, "recover", return_value=True) as recover):
                self.assertEqual(fair.opening(args), 0)
            scenes = ["opening", "early-shift", "oven-crew", "recall", "delivery"]
            self.assertEqual(commands[1:], [["piepass", "scene", scene, "--aws", "--access-logs"]
                                            for scene in scenes])
            self.assertEqual(logs.call_args_list, [mock.call(RUN, True), mock.call(RUN, False)])
            recover.assert_called_once_with(RUN, args.region)

    def test_denied_preflight_creates_no_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = SimpleNamespace(visitor_cidr="192.0.2.1/32")
            with (mock.patch.object(fair, "STATE", Path(tmp) / "aws"),
                  mock.patch.object(fair, "preflight", side_effect=RuntimeError("AccessDenied")),
                  mock.patch.object(fair, "child") as create):
                with self.assertRaisesRegex(RuntimeError, "AccessDenied"):
                    fair.opening(args)
                create.assert_not_called()


    def test_deadline_terminates_the_provisioning_process(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            fair.child([sys.executable, "-c", "import time; time.sleep(60)"], time.monotonic() + 0.2)

    def test_success_failure_and_interrupt_all_run_cleanup(self):
        for outcomes in ([0, 0], [5], [InterruptedError("interrupted")],
                         [subprocess.TimeoutExpired("up", 0)]):
            with self.subTest(outcomes=outcomes), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                state = root / "aws"
                args = SimpleNamespace(account="123456789012", region="us-west-2",
                                       visitor_cidr="192.0.2.1/32", piepass="piepass")
                results = iter(outcomes)
                def launch(*_):
                    state.mkdir(exist_ok=True)
                    (state / "run.json").write_text(json.dumps({
                        "account": args.account, "region": args.region, "fair": RUN}))
                    outcome = next(results)
                    if isinstance(outcome, Exception):
                        raise outcome
                    return outcome
                # Redirect the successful run archive as well as the working state.
                original_path = Path
                def scoped_path(value):
                    return root / "closed" if value == ".lab/closed" else original_path(value)
                with (mock.patch.object(fair, "STATE", state),
                      mock.patch.object(fair, "Path", side_effect=scoped_path),
                      mock.patch.object(fair, "child", side_effect=launch),
                      mock.patch.object(fair, "preflight"),
                      mock.patch.object(fair, "recover", return_value=True) as recover):
                    if isinstance(outcomes[0], Exception):
                        with self.assertRaises(type(outcomes[0])):
                            fair.opening(args)
                    else:
                        self.assertEqual(fair.opening(args), outcomes[-1])
                    recover.assert_called_once_with(RUN, args.region)
                self.assertTrue((root / "closed" / RUN / "closing").exists())


class EvidenceTests(TestCase):
    def test_empty_close_can_only_be_confirmed_by_the_nlb(self):
        knock = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/live-probes"))["knock"]
        for stderr, code, observed in (
                (b"SSL3 alert read:warning:close notify", 0, "close_notify"),
                (b"", 0, "connection closed"),
                (b"error:unexpected eof while reading", 1, "connection closed"),
                (b"SSL_connect:SSLv3/TLS write client certificate\nread:errno=54", 1, "connection ended during TLS")):
            with (self.subTest(observed=observed), tempfile.TemporaryDirectory() as tmp,
                  mock.patch.dict(knock.__globals__, STATE=Path(tmp)), mock.patch("time.sleep"),
                  mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], code, b"", stderr)),
                  redirect_stdout(StringIO()) as stdout):
                sample = knock("localhost", "pincher", "kitchen", "revoked", "recall")
                self.assertEqual(sample["transport"], observed)
                self.assertEqual(sample["openssl_exit"], code)
                self.assertIsNone(sample["http_status"])
                self.assertIsNone(sample["receipt"])
                self.assertNotIn("tls_verify_status", sample)
                self.assertIn("Awaiting the NLB", stdout.getvalue())

    def test_wrong_server_or_connection_failure_is_inconclusive(self):
        knock = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/live-probes"))["knock"]
        for errors, message in ((b"error:certificate verify failed", "server certificate verification"),
                                (b"connect:Connection refused", "endpoint unreachable")):
            with (self.subTest(errors=errors), tempfile.TemporaryDirectory() as tmp,
                  mock.patch.dict(knock.__globals__, STATE=Path(tmp)), mock.patch("time.sleep"),
                  mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1, b"", errors)),
                  redirect_stdout(StringIO()), self.assertRaisesRegex(RuntimeError, f"Inconclusive.*{message}")):
                knock("localhost", "pincher", "kitchen", "revoked", "recall")

    def test_404_is_observed_http_and_wrong_receipt_does_not_pass(self):
        knock = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/live-probes"))["knock"]
        http = b"HTTP/1.0 404 Not Found\r\n\r\nNo string in the kitchen.\n"
        reply = subprocess.CompletedProcess([], 0, http, b"")
        with (tempfile.TemporaryDirectory() as tmp, mock.patch.dict(knock.__globals__, STATE=Path(tmp)),
              mock.patch("time.sleep"), mock.patch("subprocess.run", return_value=reply),
              redirect_stdout(StringIO())):
            sample = knock("localhost", "ribbon", "kitchen", "missing", "wrong-door", "/string")
            self.assertEqual((sample["http_status"], sample["receipt"]), (404, "No string in the kitchen."))
            with self.assertRaisesRegex(RuntimeError, "Inconclusive.*expected HTTP 200"):
                knock("localhost", "fern", "kitchen", "pies", "recall")

    def test_scene_requires_a_unique_expected_failure_log(self):
        api = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/live-probes"))
        run_scene = api["main"]
        fair_run = {"account": "123456789012", "region": "us-west-2", "cidr": "192.0.2.1/32", "fair": RUN}
        bucket = f"{fair_run['account']}-{fair_run['region']}-{RUN}"
        resource = f"net/{RUN}/abc"
        def logline(start, verdict, source_port):
            fields = ["-"] * 26
            fields[:4] = ["tls", "3.0", "-", resource]
            fields[5:7] = [f"192.0.2.1:{source_port}", "192.0.2.2:443"]
            fields[21:23] = [f"1970-01-01T00:00:{start}", verdict]
            return " ".join(fields)

        def sample(host, actor, door, expected, scene, path, **options):
            if actor == "ribbon":
                return dict(actor=actor, door=door, path=path, port=443, start=9, end=11, expected=expected,
                            previous_receipts=0, http_status=None, receipt=None, openssl_exit=0, transport="close_notify")
            return dict(actor=actor, door=door, path=path, port=443, start=29, end=31, expected=expected,
                        previous_receipts=0, http_status=200, receipt="KITCHEN | mince pies on the cooling rack",
                        openssl_exit=0, transport="HTTP/1.0 200 OK")

        reason = "Failed:CertificateFilterNoMatch"
        for statuses, failure in (([reason], None), ([], "missing matched"), (["Success"], "logged Success"),
                                  ([reason, reason], "multiple NLB records")):
            with self.subTest(statuses=statuses), tempfile.TemporaryDirectory() as tmp:
                state = Path(tmp)
                (state / "run.json").write_text(json.dumps(fair_run))
                public_ca = state / "pki/proof-of-crust/doors/ca.pem"
                public_ca.parent.mkdir(parents=True)
                public_ca.touch()
                def aws(service, operation, *args):
                    if operation == "describe-load-balancers":
                        return {"LoadBalancers": [{"LoadBalancerArn": "arn:example:loadbalancer/" + resource,
                                                   "DNSName": "localhost"}]}
                    if operation == "describe-load-balancer-attributes":
                        return {"Attributes": [{"Key": "access_logs.s3." + k, "Value": v} for k,v in
                                               [("enabled", "true"), ("bucket", bucket), ("prefix", "tls-probe")]]}
                    if operation == "list-objects-v2":
                        return {"Contents": [{"Key": "batch.gz"}]}
                    if operation == "get-object":
                        with gzip.open(args[-1], "wt") as logs:
                            print(logline("30", "Success", 10020), file=logs)
                            for i, verdict in enumerate(statuses):
                                print(logline("10", verdict, 10001+i), file=logs)
                        return {}
                    self.fail(operation)
                catalog = {"scenes": [{"id": "job-check", "probes": [
                    ["ribbon", "kitchen", "/string", "filter"], ["fern", "kitchen", "/pies", "pies"]]}]}
                original_read = Path.read_text
                def read(path, *args, **kwargs):
                    if path == Path("lab/story.json"):
                        return json.dumps(catalog)
                    return original_read(path, *args, **kwargs)
                with (mock.patch.dict(run_scene.__globals__, STATE=state, aws=aws, knock=sample),
                      mock.patch.object(Path, "read_text", read), mock.patch("time.monotonic", side_effect=[0, 601]),
                      redirect_stdout(StringIO())):
                    folder = state / "evidence/job-check"
                    if failure:
                        with self.assertRaisesRegex(RuntimeError, f"Inconclusive.*{failure}"):
                            run_scene("job-check", story=True)
                        self.assertFalse((folder / "results.json").exists())
                    else:
                        run_scene("job-check", story=True)
                        denial, control = json.loads((folder / "results.json").read_text())
                        self.assertEqual((denial["transport"], denial["tls_verify_status"]), ("close_notify", reason))
                        self.assertIsNone(denial["http_status"])
                        self.assertEqual((control["http_status"], control["tls_verify_status"]), (200, "Success"))

    def test_naive_utc_log_time_matches_only_the_expected_door_and_window(self):
        match = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/live-probes"))["match"]
        probe = dict(start=9, end=11, port=8443, records=set(), statuses=set())
        fields = ["-"] * 23
        fields[:4] = ["tls", "3.0", "-", "net/" + RUN + "/abc"]
        fields[5:7] = ["192.0.2.1:10000", "192.0.2.2:8443"]
        fields[21:] = ["1970-01-01T00:00:10", "Failed:CertificateFilterNoMatch"]
        for index, value in ((3, "net/foreign/abc"), (5, "192.0.2.3:10000"),
                             (6, "192.0.2.2:443"), (21, "1970-01-01T00:00:12Z")):
            altered = fields.copy()
            altered[index] = value
            match(" ".join(altered), fields[3], "192.0.2.1", [probe])
        self.assertFalse(probe["records"])
        for _ in range(2):
            match(" ".join(fields), fields[3], "192.0.2.1", [probe])
        self.assertEqual(probe["statuses"], {"Failed:CertificateFilterNoMatch"})
        self.assertEqual(len(probe["records"]), 1)


if __name__ == "__main__":
    main()
