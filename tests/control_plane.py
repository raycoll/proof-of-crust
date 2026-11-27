#!/usr/bin/env python3
"""Offline contract test for the AWS commands, including interrupted imports and retries."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]

def stub(args):
    store = Path(".lab/stub.json")
    data = json.loads(store.read_text())
    story = data.get("story", False)
    cmds = data.setdefault("calls", [])
    service, op, *rest = args
    cmds.append([service, op])
    def arg(name):
        return rest[rest.index(name) + 1]
    def query():
        return arg("--query")
    answer = ""
    failure = False
    if service == "cloudformation":
        stack = arg("--stack-name")
        stacks = data.setdefault("stacks", [])
        if op == "deploy":
            assert Path(arg("--template-file")).is_file()
            assert {"lab=nlb-mtls", "FairRun="+os.environ["FAIR"], "lab-expires-at="+os.environ["FAIR_EXPIRES_AT"]} <= set(rest)
            if stack not in stacks:
                stacks.append(stack)
        elif op == "describe-stacks":
            if stack not in stacks:
                answer, failure = "(ValidationError) stack does not exist", True
            elif "StackId" in query():
                answer = stack
            else:
                key = query().split("'")[1]
                answer = {"Vpc":"fair-vpc","Target":"counter","Host":"localhost","Nlb":"fair-nlb","Bucket":"shelf",
                          "Group":stack+"-group","Store":stack+"-store", "Subnet":"lane", "Guard":"door-guard",
                          "ShopcounterArn":"counter-nlb", "KitchenGroupArn":"kitchen-group",
                          "ShopcounterGroupArn":"shopcounter-group","StoreArn":"shared-store"}[key]
                if data.get("missing_outputs") and key in {"Nlb","Store","Bucket"}:
                    answer = "None"
        elif op == "list-stack-resources":
            assert stack in stacks
            logical = query().split("'")[1]
            answer = {"Doors":"fair-nlb","Store":stack+"-store","Shelf":"shelf"}[logical]
        elif op == "delete-stack":
            if stack != os.environ["FAIR"] or not data.get("objects"):
                stacks.remove(stack)
        elif op == "wait" and "stack-delete-complete" in rest and stack in stacks:
            answer, failure = "DELETE_FAILED: bucket contains objects", True
        elif op != "wait":
            raise AssertionError(args)
    elif service == "acm":
        certs = data.setdefault("certs", [])
        if op == "import-certificate":
            door = Path(arg("--certificate")).stem
            assert door in {"kitchen","hatch","shopcounter"} and door not in certs
            assert Path(arg("--private-key")).stem == door
            door_ca = "proof-of-crust/doors/ca.pem" if story else "server/ca.pem"
            assert arg("--certificate-chain") == f"fileb://{os.environ['PIEPASS_STATE']}/pki/{door_ca}"
            certs.append(door)
            answer = door
            failure = door == "kitchen"
        elif op == "list-certificates":
            assert set(arg("--includes").removeprefix("keyTypes=").split(",")) == {"RSA_2048", "EC_secp384r1"}
            domain = query().split("'")[1]
            answer = next((c for c in certs if c+".bakery" == domain), "")
        elif op == "list-tags-for-certificate":
            assert arg("--certificate-arn") in certs
            answer = os.environ["FAIR"]
        elif op == "delete-certificate":
            if data.pop("cert_in_use", False):
                answer, failure = "(ResourceInUseException) waiting for listener removal", True
            else:
                certs.remove(arg("--certificate-arn"))
        else:
            raise AssertionError(args)
    elif service == "elbv2":
        doors=data.setdefault("doors",{})
        if story and op in {"describe-load-balancers", "describe-trust-stores"}:
            pass
        elif op == "describe-listeners":
            if story and query() == "Listeners[].MutualAuthentication":
                answer = json.dumps(doors)
            elif query() == "Listeners[0].MutualAuthentication.Mode":
                assert arg("--listener-arns") in doors
                answer = "verify"
            elif "||" in query() or query() == "Listeners[].ListenerArn":
                answer = " ".join(doors)
            else:
                port=query().split("`")[1]
                key = arg("--load-balancer-arn") if story else port
                answer=key if key in doors else "None"
        elif op == "modify-listener" and "--mutual-authentication" in rest:
            assert arg("--mutual-authentication") == "Mode=off"
            data.setdefault("detached", []).append(arg("--listener-arn"))
        elif op in {"create-listener","modify-listener"}:
            request=json.loads(Path(arg("--cli-input-json").removeprefix("file://")).read_text())
            port=str(request.get("Port",request.get("ListenerArn")))
            key = request.get("LoadBalancerArn", request.get("ListenerArn")) if story else port
            assert (key in doors) == (op == "modify-listener")
            if story:
                assert request["SslPolicy"] == "ELBSecurityPolicy-TLS13-1-3-2021-06"
            if op == "create-listener":
                door = ({"fair-nlb":"kitchen","counter-nlb":"shopcounter"}[key] if story else
                        {"443":"kitchen","8443":"hatch"}[port])
                assert {t["Key"]:t["Value"] for t in request["Tags"]} == {"lab":"nlb-mtls","FairRun":os.environ["FAIR"],"lab-expires-at":os.environ["FAIR_EXPIRES_AT"]}
                assert request["Certificates"] == [{"CertificateArn":door}]
                assert request["DefaultActions"][0]["TargetGroupArn"].endswith(door+"-group")
            auth = request["MutualAuthentication"]
            assert auth["Mode"] == "verify" and auth["TrustStoreArn"].endswith("-store")
            if story:
                assert auth["TrustStoreArn"] == "shared-store"
            doors[key]=auth["ClientCertificateIdentityFilters"]
        elif op == "describe-tags":
            foreign = data.get("foreign_listener") and arg("--resource-arns") != "fair-nlb"
            run_tag = "pie-0000000000" if foreign else os.environ["FAIR"]
            answer = json.dumps([["lab","nlb-mtls"],["FairRun",run_tag]])
        elif op == "delete-load-balancer":
            doors.clear()
        elif op == "delete-listener":
            port = arg("--listener-arn")
            if data.get("missing_outputs"):
                assert port in data.get("detached", [])
            del doors[port]
        elif op == "describe-trust-store-associations":
            assert not doors
            answer="0"
        elif op == "describe-trust-store-revocations":
            if arg("--trust-store-arn").endswith(("kitchen-store", "shared-store")) and data.get("crl"):
                answer="1"
        elif op == "add-trust-store-revocations":
            assert not data.get("crl") and "S3Key=bakery.crl.pem" in arg("--revocation-contents")
            data["crl"]=True
            pki = ".lab/aws-story/pki" if story else ".lab/aws/pki"
            shutil.copyfile(Path(pki)/"bakery.crl.pem",".lab/registered.pem")
            failure=True  # The service registered the file before the response was lost.
        elif op == "get-trust-store-revocation-content":
            assert data["crl"] and arg("--revocation-id") == "1"
            answer="https://offline.invalid/registered"
        elif op == "remove-trust-store-revocations":
            data["crl"]=False
        elif op != "wait":
            raise AssertionError(args)
    elif service == "s3" and op == "cp":
        assert Path(rest[0]).is_file()
        objects=data.setdefault("objects",[])
        if rest[1] not in objects:
            objects.append(rest[1])
    elif service == "s3api" and op == "list-objects-v2":
        prefix = "s3://" + arg("--bucket") + "/"
        answer = json.dumps({"Contents": [{"Key": name[len(prefix):]} for name in data.get("objects", [])
                                          if name.startswith(prefix)]})
    elif service == "s3api" and op == "delete-object":
        key=f"s3://{arg('--bucket')}/{arg('--key')}"
        assert key in data["objects"], "unnecessary DeleteObject for nonexistent key"
        data["objects"].remove(key)
    else:
        raise AssertionError(args)
    store.write_text(json.dumps(data))
    if answer:
        print(answer, file=sys.stderr if failure else sys.stdout)
    return int(failure)

def exercise():
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        for folder in ["scripts","infra","lab"]:
            shutil.copytree(ROOT/folder,base/folder)
        (base/"node_modules").symlink_to(ROOT/"node_modules",target_is_directory=True)
        (base/"bin").mkdir()
        (base/"bin/aws").symlink_to(Path(__file__).resolve())
        (base/"bin/curl").symlink_to(Path(__file__).resolve())
        env=dict(os.environ, PATH=str(base/"bin")+os.pathsep+os.environ["PATH"],
                 FAIR="pie-aaaaaaaaaa", FAIR_EXPIRES_AT="2100-01-01T00:00:00Z", AWS_REGION="us-east-1", VISITOR_CIDR="192.0.2.1/32",
                 PIEPASS_STATE=".lab/aws", PIEPASS_RUN="pie-aaaaaaaaaa", PIEPASS_OUT=".lab/aws/assembly")
        def run(*args, fail=False):
            proc=subprocess.run(args,cwd=base,env=env,capture_output=True,text=True)
            assert (proc.returncode != 0) == fail,(args,proc.stdout,proc.stderr)
        def cloud():
            return json.loads((base/".lab/stub.json").read_text())
        run("bash","scripts/pki","init")
        (base/".lab/stub.json").write_text("{}")
        run("node","infra/app.cjs")
        run("bash","scripts/aws-lab","up",fail=True)
        run("bash","scripts/aws-lab","up")
        run("bash","scripts/aws-lab","up")
        assert cloud()["calls"].count(["acm","import-certificate"]) == 2
        for row in json.loads((base/"lab/scenes.json").read_text()):
            env["PIEPASS_SCENE"]=row["id"]
            run("node","infra/app.cjs")
            if row["id"]=="recall":
                run("bash","scripts/pki","revoke")
                run("bash","scripts/aws-lab","apply","recall",fail=True)
                registered = base/".lab/registered.pem"
                intended = registered.read_bytes()
                # Same issuer and number of entries, but a different signed file.
                run("bash","scripts/pki","revoke")
                run("bash","scripts/aws-lab","apply","recall",fail=True)
                (base/".lab/aws/pki/bakery.crl.pem").write_bytes(intended)
            for _ in range(2):
                run("bash","scripts/aws-lab","apply",row["id"])
            assert cloud()["doors"]["443"] == ([row["kitchen"]] if row["kitchen"] else [])
            if "hatch" in row:
                assert cloud()["doors"]["8443"] == [row["hatch"]]
        assert cloud()["calls"].count(["elbv2","add-trust-store-revocations"]) == 1
        saved = base/".lab/aws"
        shutil.move(saved, base/".lab/archived")
        recovered = base/".lab/recovered"
        recovered.mkdir()
        (recovered/"fair").write_text(env["FAIR"])
        (recovered/"region").write_text(env["AWS_REGION"])
        for i, cert in enumerate(cloud()["certs"]):
            (recovered/f"recovered-{i}-arn").write_text(cert)
        env.update(PIEPASS_STATE=str(recovered), PIEPASS_RECOVERY="true", PIEPASS_PIN_ACCOUNT="123456789012")
        state = cloud()
        state.update(foreign_listener=True, missing_outputs=True)
        (base/".lab/stub.json").write_text(json.dumps(state))
        close_command = ("bash","-c","source scripts/counter; source scripts/close; close_fair")
        run(*close_command,fail=True)
        state = cloud()
        assert state["doors"] and not any(op in {"delete-listener", "delete-load-balancer"} for _,op in state["calls"])
        state.update(foreign_listener=False, cert_in_use=True)
        (base/".lab/stub.json").write_text(json.dumps(state))
        run(*close_command, fail=True)
        assert cloud()["certs"] and not cloud()["stacks"] and not cloud()["objects"]
        run(*close_command)
        run(*close_command)
        final=cloud()
        assert not any(final.get(k) for k in ("stacks","certs","doors","crl","objects"))
            # A denied first upload leaves an empty bucket and no DeleteObject permissions.
        # A populated bucket with an unrelated key must survive attempted stack removal.
        for objects in ([], ["s3://shelf/bakery.pem", "s3://shelf/unexpected-file"]):
            saved = {"stacks": [env["FAIR"]], "objects": objects}
            (base/".lab/stub.json").write_text(json.dumps(saved))
            run(*close_command, fail=bool(objects))
            after = cloud()
            assert after["objects"] == objects and bool(after["stacks"]) == bool(objects)
            assert ["s3api", "delete-object"] not in after["calls"]
            assert ["cloudformation", "delete-stack"] in after["calls"]
    print("Offline AWS call contract passed, including import recovery, lost local state, missing stack outputs, foreign ownership, and repeated teardown.")

if __name__ == "__main__":
    if Path(sys.argv[0]).name == "curl":
        assert "https://offline.invalid/registered" in sys.argv
        shutil.copyfile(".lab/registered.pem",sys.argv[sys.argv.index("--output")+1])
        sys.exit(0)
    if Path(sys.argv[0]).name=="aws":
        sys.exit(stub(sys.argv[1:]))
    exercise()
