import argparse
from ipaddress import IPv4Address
import sys


def Main(argv=None):
    parser = argparse.ArgumentParser(description="Preview a TCP SYN packet or send a bounded loopback test.")
    parser.add_argument("-d", "--target", "--ddos", required=True, help="destination IPv4 address")
    parser.add_argument("-p", "--port", type=int, required=True, help="destination port (1–65535)")
    parser.add_argument("-n", "--count", type=int, default=1, help="packets to send (1–100, default: 1)")
    parser.add_argument("--send", action="store_true", help="send to loopback with one second between packets")
    args = parser.parse_args(argv)

    try:
        target = IPv4Address(args.target)
    except ValueError:
        parser.error("target must be a single IPv4 address")
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    if not 1 <= args.count <= 100:
        parser.error("count must be between 1 and 100")
    if args.send and not target.is_loopback:
        parser.error("--send requires a loopback target (127.0.0.0/8)")

    try:
        from scapy.all import IP, TCP, send
        from scapy.error import Scapy_Exception
    except ImportError as error:
        print(f"Dependency error: {error}. Run: python -m pip install -r requirements.txt", file=sys.stderr)
        return 1

    try:
        packet = IP(dst=str(target)) / TCP(sport=49152, dport=args.port, flags="S")
        if not args.send:
            print(f"Preview: TCP SYN to {target}:{args.port}")
            packet.show2()
            return 0

        sent = send(packet, count=args.count, inter=1, verbose=0, return_packets=True)
        print(f"Sent {len(sent)}/{args.count} packet(s) to {target}:{args.port}")
        if len(sent) != args.count:
            print("Interrupted by user.")
            return 130
        return 0
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
        return 130
    except PermissionError as error:
        print(f"Permission error: {error}. Raw packet sending requires root/administrator privileges.", file=sys.stderr)
        return 1
    except (OSError, Scapy_Exception) as error:
        print(f"Packet error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(Main())
