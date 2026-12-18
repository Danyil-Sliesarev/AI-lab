import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from app.settings import Settings

def request(base,path,text=None,token=None):
    data=None if text is None else json.dumps({"text":text}).encode()
    headers={"Content-Type":"application/json"}
    if token:
        headers["X-Access-Token"]=token
    try:
        with urlopen(Request(base+path,data=data,headers=headers),timeout=10) as response:
            return response.status,response.read()
    except HTTPError as error:
        return error.code,error.read()

def check(base, settings):
    token=settings.access_token.get_secret_value()
    code, body=request(base,"/api/health")
    health=json.loads(body)
    assert code==200 and health["status"]=="ok" and health["storage"]=="ok",health
    assert code==200 and request(base,"/")[0]==200
    assert request(base,"/api/triage","Принтер зажував папір")[0]==401
    assert request(base,"/api/triage","x",token)[0]==422
    for ticket,category in [
        ("Принтер зажував папір","printer"),
        ("Проєктор не бачить HDMI","classroom"),
        ("Підкажіть, будь ласка","unknown"),
    ]:
        code, body=request(base,"/api/triage",ticket,token)
        assert code==200 and json.loads(body)["category"]==category,(code,body)
    print(f"Smoke OK: {health['provider']} / {health['version']} / {health['template']}")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8000")
    check(parser.parse_args().url.rstrip("/"),Settings())
