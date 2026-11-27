"""Run the two-door AWS path against CLI doubles. No AWS credentials needed."""
from contextlib import redirect_stdout, redirect_stderr
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
from threading import Thread
from unittest import TestCase, main, mock

ROOT = Path(__file__).resolve().parents[1]
STORY = json.loads((ROOT / "lab/story.json").read_text())
RUN = "pie-aaaaaaaaaa"


class StoryInfraTests(TestCase):
    def test_acm_inventory_includes_both_certificate_profiles(self):
        fair = runpy.run_path(str(ROOT / "scripts/fairctl"))
        cert = {"DomainName": "kitchen.bakery", "CertificateArn": "imported-door"}
        tags = [{"Key": "lab", "Value": "nlb-mtls"}, {"Key": "FairRun", "Value": RUN},
                {"Key": "lab-expires-at", "Value": "2099-01-01T00:00:00Z"}]

        def aws(service, action, *args, **kwargs):
            if (service, action) == ("acm", "list-certificates"):
                self.assertIn("keyTypes=RSA_2048,EC_secp384r1", args)
                return {"CertificateSummaryList": [cert]}
            if (service, action) == ("acm", "list-tags-for-certificate"):
                return {"Tags": tags}
            return {}

        with mock.patch.dict(fair["certificates"].__globals__, aws=aws, tagged_resources=list):
            fair["preflight"]()
            self.assertEqual(list(fair["certificates"](RUN)), [cert])

    def test_deploy_commands_and_policy_updates(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name in ("scripts", "infra", "lab"):
                shutil.copytree(ROOT / name, base / name)
            (base / "node_modules").symlink_to(ROOT / "node_modules", target_is_directory=True)
            (base / "bin").mkdir()
            for cmd in ("aws", "curl"):
                (base / "bin" / cmd).symlink_to(ROOT / "tests/control_plane.py")
            env = dict(os.environ, PATH=str(base / "bin") + os.pathsep + os.environ["PATH"],
                       FAIR=RUN, FAIR_EXPIRES_AT="2100-01-01T00:00:00Z",
                       AWS_REGION="us-west-2", VISITOR_CIDR="192.0.2.1/32", PIEPASS_PIN_ACCOUNT="123456789012")
            state = base / ".lab/aws-story"
            state.mkdir(parents=True)
            (state / "fair").write_text(RUN)
            (state / "region").write_text(env["AWS_REGION"])
            cloud_path = base / ".lab/stub.json"
            cloud_path.write_text(json.dumps(dict(story=True)))

            def stage(scene, interrupted=False):
                proc = subprocess.run(["bash", "scripts/story-aws", scene], env=env, cwd=base,
                                      capture_output=True, text=True)
                self.assertEqual(proc.returncode != 0, interrupted, (scene, proc.stderr, proc.stdout))
                return json.loads(cloud_path.read_text())

            trusted = None
            for beat in STORY["scenes"]:
                scene = beat["id"]
                if scene in ("opening", "recall"):
                    # The CLI double interrupts after a successful ACM import / CRL registration.
                    stage(scene, interrupted=True)
                cloud = stage(scene)
                if scene == "opening":
                    trusted = (state / "pki/shared.pem").read_bytes()
                if scene == "turtle":
                    self.assertTrue((state / "pki/cookie-guest/turtle.pem").is_file())
                    self.assertEqual((state / "pki/shared.pem").read_bytes(), trusted)
                    self.assertNotIn((state / "pki/cookie-guest/cookies/ca.pem").read_bytes(), trusted)
                rules = STORY["kitchen_filters"] if beat.get("filtered") else []
                self.assertEqual(cloud["doors"], {"fair-nlb": rules, "counter-nlb": []})
                if scene == "recall":
                    self.assertTrue(cloud["crl"])
                    stage(scene)
            self.assertEqual(cloud["calls"].count(["acm", "import-certificate"]), 2)
            self.assertEqual(cloud["calls"].count(["elbv2", "add-trust-store-revocations"]), 1)
            self.assertEqual(cloud["objects"], ["s3://shelf/shared.pem", "s3://shelf/bakery.crl.pem"])
            resources = [resource for template in (state / "assembly").glob("*.template.json")
                         for resource in json.loads(template.read_text())["Resources"].values()]
            lbs = [r["Properties"] for r in resources if r["Type"].endswith("::LoadBalancer")]
            self.assertEqual(len(lbs), 2)
            self.assertTrue(all(lb["Type"] == "network" for lb in lbs))
            store, = [r for r in resources if r["Type"].endswith("::TrustStore")]
            self.assertEqual(store["Properties"]["CaCertificatesBundleS3Key"], "shared.pem")
            groups = [r["Properties"] for r in resources if r["Type"].endswith("::TargetGroup")]
            self.assertEqual({g["Port"] for g in groups}, {8081, 8082})
            self.assertTrue(all(g["HealthCheckPath"] == "/healthz" for g in groups))

    def test_backend_matches_the_three_http_outcomes(self):
        handler = runpy.run_path(str(ROOT / "infra/story-backend.py"))["Receipts"]
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            port = server.server_port
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                with redirect_stderr(StringIO()):
                    for configured, path, status, body in [
                        (8082, "/string", 200, b"SHOPCOUNTER | one spool of red string\n"),
                        (8081, "/string", 404, b"No string in the kitchen.\n"),
                        (8081, "/pies", 200, b"KITCHEN | mince pies on the cooling rack\n"),
                        (8082, "/pies", 404, b"No such receipt.\n"),
                        (8082, "/healthz", 200, b"ready\n"),
                    ]:
                        server.server_port = configured
                        with self.subTest(configured=configured, path=path):
                            client = HTTPConnection("127.0.0.1", port, timeout=2)
                            try:
                                client.request("GET", path)
                                response = client.getresponse()
                                self.assertEqual((response.status, response.read()), (status, body))
                            finally:
                                client.close()
            finally:
                server.shutdown()
                thread.join()

    def test_failed_story_always_closes_logs_and_recovers(self):
        from types import SimpleNamespace
        ns = runpy.run_path(str(ROOT / "scripts/fairctl"))
        func = ns["present_story"]
        args = SimpleNamespace(account="123456789012", region="us-west-2", visitor_cidr="192.0.2.1/32", with_turtle=False)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ), redirect_stdout(StringIO()):
            old = os.getcwd()
            os.chdir(tmp)
            try:
                Path("lab").symlink_to(ROOT / "lab")
                with mock.patch.dict(func.__globals__, STATE=Path(".lab/aws"), preflight=mock.Mock(),
                                     child=mock.Mock(side_effect=[0, 0, 1]), presentation_logs=mock.Mock(),
                                     recover=mock.Mock(return_value=True)):
                    self.assertEqual(func(args), 1)
                    recovered = func.__globals__["recover"].call_args.args[0]
                    logs = func.__globals__["presentation_logs"]
                    self.assertEqual(logs.call_args_list, [mock.call(recovered, True, story=True),
                                     mock.call(recovered, False, story=True)])
                    self.assertTrue(Path(".lab/closed", recovered, "run.json").is_file())
                for args.with_turtle in (False, True):
                    child = mock.Mock(return_value=0)
                    with mock.patch.dict(func.__globals__, STATE=Path(".lab/aws"), preflight=mock.Mock(),
                                         child=child, presentation_logs=mock.Mock(), recover=mock.Mock(return_value=True)):
                        self.assertEqual(func(args), 0)
                    probes = [c.args[0][2] for c in child.call_args_list if c.args[0][0] == "python3"]
                    expected = [beat["id"] for beat in STORY["scenes"] if args.with_turtle or not beat.get("encore")]
                    self.assertEqual(probes, expected)
                log_errors = [RuntimeError("Enabling log delivery failed"), RuntimeError("Disabling log delivery failed")]
                with mock.patch.dict(func.__globals__, STATE=Path(".lab/aws"), preflight=mock.Mock(),
                                     child=mock.Mock(return_value=0), presentation_logs=mock.Mock(side_effect=log_errors),
                                     recover=mock.Mock(return_value=False), main=lambda: func(args)):
                    with self.assertRaises(SystemExit) as failure:
                        ns["cli"]()
                self.assertRegex(str(failure.exception),
                                 r"(?s)Enabling log delivery failed.*Disabling log delivery failed.*Cleanup incomplete")
                self.assertTrue(Path(".lab/aws-story/run.json").is_file())
            finally:
                os.chdir(old)

    def test_each_nlb_must_use_the_managed_log_bucket_and_prefix(self):
        ns = runpy.run_path(str(ROOT / "scripts/live-probes"))
        func = ns["main"]
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            run = dict(account="123456789012", region="us-west-2", fair=RUN)
            (state / "run.json").write_text(json.dumps(run))
            bucket = "-".join(run.values())
            good = {"access_logs.s3.enabled": "true", "access_logs.s3.bucket": bucket,
                    "access_logs.s3.prefix": "tls-probe"}
            for key, wrong in [("access_logs.s3.bucket", "another-bucket"), ("access_logs.s3.prefix", "other")]:
                def aws(_service, op, _option, name):
                    if op == "describe-load-balancers":
                        return {"LoadBalancers": [{"LoadBalancerArn": name}]}
                    attrs = good if name == RUN else {**good, key: wrong}
                    return {"Attributes": [{"Key": k, "Value": v} for k, v in attrs.items()]}
                with mock.patch.dict(func.__globals__, STATE=state, aws=aws, knock=mock.Mock()):
                    with self.assertRaisesRegex(RuntimeError, "bucket|prefix"):
                        func("opening", story=True)
                    func.__globals__["knock"].assert_not_called()

    def test_dawn_probe_keeps_client_results_separate_from_the_revocation_verdict(self):
        knock = runpy.run_path(str(ROOT / "scripts/live-probes"))["knock"]
        request = b"HTTP/1.0 200 OK\r\n\r\nKITCHEN | mince pies on the cooling rack\n"
        timeout = subprocess.TimeoutExpired("openssl", 10, output=request)
        refused = subprocess.CompletedProcess([], 1, b"", b"tlsv1 alert certificate revoked:SSL alert number 44")
        served = subprocess.CompletedProcess([], 0, request, b"")
        broken = subprocess.CompletedProcess([], 1, request, b"TLS error")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(knock.__globals__, STATE=Path(tmp)), \
                mock.patch("time.sleep"), mock.patch("subprocess.run", side_effect=[timeout, refused, served, broken]), \
                redirect_stdout(StringIO()) as transcript:
            knock("localhost", "pincher", "kitchen", "revoked", "recall")
            self.assertIn("timed out", transcript.getvalue())
            self.assertIn("SSL alert number 44", transcript.getvalue())
            self.assertIn("-tls1_3", transcript.getvalue())
            self.assertIn("no HTTP response (OpenSSL exit 1)", transcript.getvalue())
            self.assertNotIn("Failed:ClientCertCrlHit", transcript.getvalue())
            knock("localhost", "fern", "kitchen", "pies", "recall")
            self.assertIn("fern at kitchen.bakery: HTTP/1.0 200 OK", transcript.getvalue())
            with self.assertRaisesRegex(RuntimeError, "Inconclusive.*fern"):
                knock("localhost", "fern", "kitchen", "pies", "recall")

    def test_log_lines_cannot_cross_between_two_port_443_nlbs(self):
        match = runpy.run_path(str(ROOT / "scripts/live-probes"))["match"]
        fields = ["-"] * 23
        fields[:4] = ["tls", "3.0", "-", "net/kitchen/one"]
        fields[5:7] = ["192.0.2.1:10000", "192.0.2.2:443"]
        fields[21:] = ["1970-01-01T00:00:10", "Failed:ClientCertCrlHit"]
        probes = [dict(resource=resource, start=9, end=11, port=443, records=set(), statuses=set())
                  for resource in ("net/kitchen/one", "net/counter/two")]
        match(" ".join(fields), fields[3], "192.0.2.1", probes)
        self.assertEqual(probes[0]["statuses"], {"Failed:ClientCertCrlHit"})
        self.assertFalse(probes[1]["statuses"])


if __name__ == "__main__":
    main()
