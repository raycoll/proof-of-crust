"""Verify the GitHub Pages inventory, asset URLs and content from the staged deck."""
import json
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest
from urllib.parse import urljoin


LAB_ONLY_EVIDENCE = {
    "cookie-cert", "cookie-check", "cookie-ribbon", "wrong-counter", "filtered-pip",
    "filtered-fern", "dawn-counter-crow", "dawn-counter-ribbon", "dawn-cart",
}


class PublishedWalkthrough(unittest.TestCase):
    def test_playback_sequence(self):
        repo = Path(__file__).resolve().parents[1]
        html = subprocess.check_output(["git", "show", ":docs/present.html"], cwd=repo, text=True)
        scripts = dict(re.findall(r'<script id="([^"]+)"[^>]*>(.*?)</script>', html, re.S))
        inputs = {key: scripts[key] for key in ("aws-commands", "access-logs")}
        script = (
            "const inputs = " + json.dumps(inputs) + ";\n"
            "const document = {getElementById: id => ({textContent: inputs[id]})};\n"
            + scripts["walkthrough-sequence"]
            + "\nconsole.log(JSON.stringify(pages));"
        )
        pages = json.loads(subprocess.check_output(["node"], input=script, text=True))
        ids = [page["id"] for page in pages]
        links = ids + [page["id"] + "-static" for page in pages if "view" in page]
        self.assertEqual(len(links), len(set(links)))
        for link in links:
            self.assertRegex(link, r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
        self.assertEqual(ids[-1], "feast")
        self.assertNotIn("cookie-courier", ids)
        self.assertTrue(LAB_ONLY_EVIDENCE.isdisjoint(ids))
        self.assertEqual(ids[:7], [
            "proof-of-crust", "the-feast-pies", "six-at-the-kitchen", "a-remarkable-caller",
            "the-day-before", "the-first-batch", "shopcounter",
        ])
        for page, label in [
            (pages[2], "Feast morning, six o’clock"),
            (pages[4], "The day before the feast"),
            (pages[ids.index("dawn")], "Back at the kitchen, six o’clock"),
        ]:
            self.assertTrue(page["chapterTitle"])
            self.assertEqual(page["title"], label)
            self.assertNotIn("caption", page)
        self.assertNotEqual(pages[2]["art"], pages[4]["art"])
        story_frames = (
            "pip", "fern", "ribbon", "hare", "crow", "opening", "door-reader",
            "ribbon-at-the-counter", "wrong-door", "shift", "ribbon-at-the-kitchen", "delivery",
            "market", "finders-keepers", "report", "dawn", "ferns-shift", "feast",
        )
        paintings = []
        for frame in story_frames:
            with self.subTest(frame=frame):
                page = pages[ids.index(frame)]
                self.assertTrue(page["wide"])
                asset, *crop = page["art"]
                self.assertEqual(crop, [0, 1, 1])
                paintings.append(asset)
        self.assertEqual(len(set(paintings)), len(story_frames))
        market = ids.index("market")
        self.assertEqual(ids[market:market + 3], ["market", "pips-cider", "finders-keepers"])
        self.assertEqual(pages[market + 1]["speaker"], "Village Clerk")
        for picture, attempt in [("ribbon-at-the-counter", "opening-ribbon"),
                                 ("ribbon-at-the-kitchen", "job-check")]:
            index = ids.index(picture)
            self.assertIn("art", pages[index])
            self.assertEqual(ids[index + 1:index + 3], [attempt, attempt + "-log"])

        commands = json.loads(inputs["aws-commands"])
        logs = json.loads(inputs["access-logs"])
        for key, entry in commands.items():
            if key in LAB_ONLY_EVIDENCE:
                continue
            with self.subTest(command=key):
                index = ids.index(key)
                primary = pages[index]["view"]
                self.assertEqual(primary["command"], entry["cmd"])
                if "scene" not in entry:
                    self.assertEqual(primary["output"], entry["result"])
                    if key in ("counter-settings", "kitchen-settings", "two-doors", "kitchen-filter", "sign-crl"):
                        self.assertEqual(pages[index + 1].get("evidence"), key)
                    for page in pages[index + 1:]:
                        if page.get("evidence") != key:
                            break
                        view = page["view"]
                        self.assertIn(view["command"] + "\n" + view["output"], entry["more"])
                    continue
                record = logs[entry["scene"]]["observed"][entry["index"]]
                log = pages[index + 1]["view"]
                self.assertEqual((log["id"], log["command"], log["output"]),
                                 (key + "-log", "", record["line"]))
                self.assertNotIn(record["line"], primary["output"])
                if record["status"] == "Success":
                    self.assertEqual(primary["output"], entry.get("more", entry["result"]))
                else:
                    self.assertTrue(primary["output"].endswith(entry["result"]))
                    self.assertIn(entry["more"].splitlines()[-1], primary["output"])
                    self.assertIn(entry["more"], [row["text"] for row in primary["staticRows"]])

    def test_project_site(self):
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp:
            site = Path(temp) / "proof-of-crust"
            subprocess.run([repo / "scripts/build-pages", site], cwd=repo, check=True)
            html = (site / "index.html").read_text(encoding="utf-8")
            paths = set(re.findall(r"""['"](art/[^'"]+)['"]""", html))
            self.assertTrue(paths)
            self.assertEqual(
                {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()},
                paths | {"index.html", "local.txt"},
            )
            self.assertEqual(
                (site / "local.txt").read_bytes(),
                subprocess.check_output(["git", "show", ":docs/LOCAL.md"], cwd=repo),
            )
            self.assertIn('href="local.txt"', html)
            for base in ("https://pages.invalid/", "https://pages.invalid/proof-of-crust/"):
                for path in paths:
                    self.assertEqual(urljoin(base + "#report", path), base + path)
            for path in paths:
                self.assertEqual(
                    (site / path).read_bytes(),
                    subprocess.check_output(["git", "show", ":" + path], cwd=repo),
                )
            source = subprocess.check_output(["git", "show", ":docs/present.html"], cwd=repo)
            self.assertIn(b'href="LOCAL.md"', source)
            self.assertEqual(html.encode(), source.replace(b"../art/", b"art/")
                             .replace(b'href="LOCAL.md"', b'href="local.txt"'))

    def test_story_pages(self):
        repo = Path(__file__).resolve().parents[1]
        html = subprocess.check_output(["git", "show", ":docs/present.html"], cwd=repo, text=True)
        story = json.loads(subprocess.check_output(["git", "show", ":lab/story.json"], cwd=repo))

        def embedded_json(name):
            match = re.search(rf'<script id="{name}" type="application/json">(.*?)</script>', html, re.S)
            self.assertIsNotNone(match, name)
            return json.loads(match[1])

        commands = embedded_json("aws-commands")
        captures = embedded_json("access-logs")
        cards = re.findall(r"^\s*\{\s*id:'([^']+)'(.*)$", html, re.M)
        self.assertTrue(cards)
        self.assertEqual(len(set(page for page, _ in cards)), len(cards))
        evidence_pages = []
        for page, definition in cards:
            with self.subTest(page=page):
                kinds = re.findall(r"\b(art|speaker|evidence):", definition)
                self.assertEqual(len(kinds), 1)
                if kinds == ["speaker"]:
                    self.assertIn("line:", definition)
                if kinds == ["art"]:
                    self.assertIn("alt:", definition)
                if kinds == ["evidence"]:
                    evidence_pages.append(re.search(r"evidence:'([^']+)'", definition)[1])
        self.assertTrue(LAB_ONLY_EVIDENCE.issubset(commands))
        self.assertCountEqual(evidence_pages, commands.keys() - LAB_ONLY_EVIDENCE)
        self.assertTrue("Local run" not in html, "Unexpected local-run label in the published deck")
        self.assertTrue("127.0.0.1" not in html, "Unexpected loopback address in the published deck")
        self.assertEqual(json.loads(commands["two-doors"]["result"]), {
            "NumberOfCaCertificates": 2, "Status": "ACTIVE",
        })
        self.assertEqual(json.loads(commands["kitchen-filter"]["result"]), story["kitchen_filters"])

        for page, subject, issuer in (
            ("hare-cert", "apple-cart", "Fair orchard CA"),
            ("pip-cert", "pip-oven", "Proof of Crust CA"),
            ("cookie-cert", "cookie-courier", "Cookie Factory CA"),
        ):
            with self.subTest(certificate=page):
                certificate = commands[page]["result"].splitlines()
                self.assertTrue(certificate[:2] == ["subject=CN=" + subject, "issuer=CN=" + issuer],
                                "The badge must show its own subject and issuer")

        # The signing key changes on every fresh run.
        crl = commands["sign-crl"]
        identifier = r"[ \t]*\n[ \t]*((?:[0-9A-F]{2}:){19}[0-9A-F]{2})[ \t]*$"
        authority = re.findall(r"^[ \t]*X509v3 Authority Key Identifier:" + identifier, crl["result"], re.M)
        signer = re.findall(r"^[ \t]*X509v3 Subject Key Identifier:" + identifier, crl["result"], re.M)
        with self.subTest(certificate="bakery CRL"):
            self.assertTrue(len(authority) == 1 and authority == signer,
                            "The CRL authority key identifier must match the bakery CA subject key identifier")
            self.assertTrue("verify OK" in crl["more"].splitlines(), "Missing successful CRL signature verification")

        # The NLB reports the presented subject only when it can parse it.
        # Match a rejected probe to the credential actually passed by the client.
        identities = {
            "pip": ("Pip", "apple"),
            "ribbon": ("Ribbon", "ribbon"),
            "fern": ("Fern", "spruce"),
            "pincher": ("Crow (Pip’s badge)", "apple"),
            "cart": ("Orchard cart", "cart"),
            "turtle": ("Cookie courier", "cookie-guest/turtle"),
        }
        verify = {
            "pies": "Success", "string": "Success", "missing": "Success",
            "filter": "Failed:CertificateFilterNoMatch",
            "revoked": "Failed:ClientCertCrlHit", "issuer": "Failed:ClientCertUntrusted",
        }
        probes = [entry for entry in commands.values() if "scene" in entry]
        mapped = {(entry["scene"], entry["index"]): entry for entry in probes}
        self.assertEqual(len(mapped), len(probes), "Each captured attempt needs its own command")
        self.assertEqual(len(mapped), 16)
        expected_pairs = set()
        scenes = {"dawn" if scene["id"] == "recall" else scene["id"]: scene for scene in story["scenes"]}
        self.assertTrue(set(captures) == set(scenes), "Unexpected or missing public capture scene")
        record_keys = {"caller", "door", "path", "status", "line", "response"}
        for key, scene in scenes.items():
            self.assertTrue(isinstance(captures[key], dict) and set(captures[key]) == {"observed"},
                            "Unexpected or missing public scene fields")
            observed = captures[key]["observed"]
            self.assertTrue(isinstance(observed, list), "Expected a public list of observations")
            self.assertEqual(len(observed), len(scene["probes"]))
            for index, (actor, door, path, outcome) in enumerate(scene["probes"]):
                with self.subTest(scene=key, index=index):
                    pair = key, index
                    expected_pairs.add(pair)
                    entry, capture = mapped[pair], observed[index]
                    self.assertTrue(isinstance(capture, dict) and set(capture) == record_keys,
                                    "Unexpected or missing public observation fields")
                    caller, credential = identities[actor]
                    self.assertTrue((capture["caller"], capture["door"], capture["path"]) == (caller, door, path),
                                    "Public observation does not match the expected caller, door and path")
                    self.assertIn("GET " + path + " HTTP/", entry["cmd"])
                    self.assertIn("-servername " + door + ".bakery ", entry["cmd"])
                    self.assertIn("-cert " + credential + ".pem -key " + credential + ".key", entry["cmd"])
                    line = capture["line"]
                    self.assertTrue(isinstance(line, str) and line.splitlines() == [line],
                                    "Expected one public NLB access-log line")
                    fields = shlex.split(line)
                    self.assertEqual(len(fields), 26, "Unexpected public NLB access-log field count")
                    self.assertTrue(fields[:2] == ["tls", "3.0"], "Unexpected public NLB access-log format")
                    self.assertTrue(fields[3:5] == ["[nlb-id]", "[listener-id]"],
                                    "NLB or listener ID is missing its public mask")
                    client = re.fullmatch(r"\[client-ip\]:([0-9]{1,5})", fields[5])
                    self.assertTrue(client is not None and 1 <= int(client[1]) <= 65535,
                                    "Client endpoint must contain the public address mask and a valid port")
                    self.assertTrue(fields[6] == "[destination-ip]:443",
                                    "Destination endpoint must contain the public address mask and port 443")
                    self.assertTrue(fields[12] in {"[certificate-arn]", "-"},
                                    "Certificate ARN must be masked when present")
                    self.assertTrue(fields[17] in (door + ".bakery", "-"), "Unexpected server name in public record")
                    self.assertTrue(fields[22] == capture["status"] == verify[outcome],
                                    "Public verification status does not match the expected outcome")
                    if actor in ("cart", "pip") and fields[22] == "Success":
                        certificate = commands["hare-cert" if actor == "cart" else "pip-cert"]["result"]
                        self.assertTrue("subject=" + fields[23] in certificate.splitlines(),
                                        "Accepted NLB subject must match the caller's certificate")
                    if outcome in ("pies", "string", "missing"):
                        headers, body = entry["result"].split("\n\n", 1)
                        status = headers.splitlines()[0]
                        self.assertEqual(status + "\n" + body, capture["response"])
                        self.assertEqual(status.split()[1], "404" if outcome == "missing" else "200")
                    else:
                        self.assertIn("HTTP response: none", entry["result"])
                        self.assertIn("OpenSSL exit: 1", entry["result"])
                        self.assertNotIn("HTTP/1.", entry["result"])
        self.assertEqual(set(mapped), expected_pairs)

        lab = subprocess.check_output(["git", "show", ":docs/LOCAL.md"], cwd=repo, text=True)
        table_rows = re.findall(r"^\| [\w-]+ \| \d{2}:\d{2}:\d{2} \| .*? \|$", lab, re.M)
        expected_rows = []
        for scene, capture in captures.items():
            for record in capture["observed"]:
                stamp = shlex.split(record["line"])[2]
                time = stamp.split("T")[1]
                request = record["door"] + ".bakery" + record["path"]
                response = record["response"].splitlines()[0].removeprefix("HTTP/1.0 ")
                expected_rows.append(
                    f'| {scene} | {time} | {record["caller"]} | {request} | {record["status"]} | {response} |'
                )
        self.assertEqual(table_rows, expected_rows)


if __name__ == "__main__":
    unittest.main()
