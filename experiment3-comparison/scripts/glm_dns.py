"""Use a second resolver for the GLM gateway if system DNS fails."""

import ipaddress
import socket
import subprocess
from unittest.mock import patch


HOST = "napi.kid1412.qzz.io"
ENDPOINT = f"https://{HOST}/v1/chat/completions"
RESOLVER = "8.8.8.8"
ENV_DNS_FALLBACK = "LLMBO_EXPERIMENT3_GLM_DNS_FALLBACK"


def public_ipv4():
    try:
        answer = subprocess.run(
            ["dig", f"@{RESOLVER}", HOST, "A", "+time=2", "+tries=1", "+noall", "+answer"],
            capture_output=True, text=True, timeout=3, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    addresses = []
    for line in answer.splitlines():
        fields = line.split()
        if len(fields) != 5 or fields[0].rstrip(".") != HOST or fields[2:4] != ["IN", "A"]:
            continue
        try:
            address = ipaddress.IPv4Address(fields[4])
        except ValueError:
            continue
        if address.is_global and not address.is_multicast:
            addresses.append(str(address))
    return list(dict.fromkeys(addresses))


def backup_resolution(on_fallback=None):
    resolve = socket.getaddrinfo

    def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        try:
            return resolve(host, port, family, type, proto, flags)
        except socket.gaierror as exc:
            if (host != HOST or port != 443 or family not in (0, socket.AF_INET)
                    or flags & socket.AI_NUMERICHOST or exc.errno not in (socket.EAI_AGAIN, socket.EAI_NONAME)):
                raise
            addresses = public_ipv4()
            if not addresses:
                raise
            results = [
                item for address in addresses
                for item in resolve(address, port, socket.AF_INET, type, proto, flags | socket.AI_NUMERICHOST)
            ]
            if on_fallback:
                on_fallback(addresses)
            return results

    return patch.object(socket, "getaddrinfo", getaddrinfo)


def request_worker(spec, payload, run_path, connection):
    from llmbo_para.electrothermal_requests import _chat_request_worker

    def record(addresses):
        import json
        from pathlib import Path

        evidence = Path(run_path) / "network-dns-fallback.json"
        evidence.write_text(json.dumps({"host": HOST, "resolver": RESOLVER, "addresses": addresses}) + "\n",
                            encoding="utf-8")

    with backup_resolution(record):
        _chat_request_worker(spec, payload, run_path, connection)
