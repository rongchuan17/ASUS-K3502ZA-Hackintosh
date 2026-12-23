"""Read-only USB/network inventory; no link or debug configuration changes."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import plistlib
import re
import subprocess

ROOT = Path(__file__).resolve().parent


def walk(value):
    if isinstance(value, list):
        for child in value:
            yield from walk(child)
    elif isinstance(value, dict):
        yield value
        yield from walk(value.get('IORegistryEntryChildren', []))


def own_subtree(node, top=True):
    if not top and node.get('IOObjectClass') == 'IOUSBHostDevice':
        return
    yield node
    for child in node.get('IORegistryEntryChildren', []):
        yield from own_subtree(child, False)


def main():
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    out = ROOT / ('network-' + now.strftime('%Y%m%d-%H%M%S-%f'))
    out.mkdir(exist_ok=False)
    commands = {}

    def run(name, argv):
        try:
            p = subprocess.run(argv, capture_output=True, timeout=45)
            commands[name] = {'argv': argv, 'returncode': p.returncode}
            stdout, stderr = p.stdout, p.stderr
        except (OSError, subprocess.TimeoutExpired) as error:
            commands[name] = {'argv': argv, 'returncode': None, 'error': str(error)}
            stdout, stderr = b'', str(error).encode()
        (out / (name + '.raw')).write_bytes(stdout)
        (out / (name + '.stderr')).write_bytes(stderr)
        return stdout if commands[name]['returncode'] == 0 else None

    boot = run('boot-first', ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid'])
    run('hardware-ports', ['/usr/sbin/networksetup', '-listallhardwareports'])
    usb = run('usb-services', ['/usr/sbin/ioreg', '-a', '-l', '-r', '-c', 'IOUSBHostDevice'])
    interfaces = run('interfaces', ['/sbin/ifconfig', '-a'])
    loaded = run('loaded', ['/usr/bin/kmutil', 'showloaded', '--list-only'])
    registry_queries = {}
    for cls in ['IOKernelDebugger', 'IOSkywalkNetworkKDPPoller', 'IOUserNetworkEthernet']:
        raw = run(cls, ['/usr/sbin/ioreg', '-a', '-l', '-r', '-c', cls])
        registry_queries[cls] = {'read_succeeded': raw is not None,
                                 'matching_registry_output_present': bool(raw)}

    devices = []
    seen = set()
    parse_errors = []
    if usb:
        try:
            for n in walk(plistlib.loads(usb)):
                if n.get('IOObjectClass') != 'IOUSBHostDevice':
                    continue
                identity = n.get('IORegistryEntryID')
                if identity is None:
                    identity = (n.get('locationID'), n.get('idVendor'), n.get('idProduct'), n.get('IORegistryEntryName'))
                if identity in seen:
                    continue
                seen.add(identity)
                chain = []
                names = []
                for child in own_subtree(n):
                    fields = {key: child[key] for key in ['IOObjectClass', 'IOClass', 'CFBundleIdentifier',
                              'CFBundleIdentifierKernel', 'IOUserClass', 'IOUserServerName', 'BSD Name',
                              'bInterfaceClass', 'bInterfaceSubClass', 'bInterfaceProtocol'] if key in child}
                    if fields:
                        chain.append(fields)
                    if isinstance(child.get('BSD Name'), str):
                        names.append(child['BSD Name'])
                devices.append({'registry_id': identity, 'product': n.get('USB Product Name'),
                                'vendor': n.get('USB Vendor Name'), 'vendor_id': n.get('idVendor'),
                                'product_id': n.get('idProduct'), 'device_version': n.get('bcdDevice'),
                                'interfaces': sorted(set(names)), 'service_chain': chain})
        except (plistlib.InvalidFileException, ValueError, TypeError) as error:
            parse_errors.append(str(error))

    summary_interfaces = []
    if interfaces:
        selected = False
        for line in interfaces.decode(errors='replace').splitlines():
            if line and not line[0].isspace():
                selected = bool(re.match(r'en\d+:', line))
                if selected:
                    summary_interfaces.append(line)
            elif selected and line.strip().startswith(('inet ', 'media:', 'status:')):
                summary_interfaces.append(line)
    end = run('boot-last', ['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid'])
    result = {'captured_local': now.isoformat(),
              'boot_uuid': boot.decode().strip() if boot else None,
              'same_boot': bool(boot and end and boot == end), 'USB_devices': devices,
              'network_interfaces': summary_interfaces, 'registry_queries': registry_queries,
              'parse_errors': parse_errors, 'commands': commands,
              'KDP_qualified_by_this_capture': False, 'network_changes': [], 'EFI_writes': [], 'power_actions': []}
    (out / 'snapshot.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    (ROOT / 'latest-network.txt').write_text(str(out) + '\n')
    print(json.dumps({'snapshot': str(out), 'boot_uuid': result['boot_uuid'], 'same_boot': result['same_boot'],
                      'USB_devices': [{k: n[k] for k in ['product', 'vendor', 'vendor_id', 'product_id', 'interfaces']}
                                      for n in devices], 'network_interfaces': summary_interfaces,
                      'registry_queries': registry_queries, 'parse_errors': parse_errors}, ensure_ascii=False))


if __name__ == '__main__':
    main()
