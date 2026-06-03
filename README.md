# Netcup DNS Manager

A command line tool to manage Netcup DNS records using configuration files.

## Features

- View current DNS status for your domains (incl. the zone TTL)
- Update DNS records from YAML configuration files
- Set the zone-wide TTL declaratively (`ttl:` per domain)
- Support for multiple domains and record types (A, AAAA, CNAME, MX, TXT, etc.)
- Dry-run mode to preview changes before applying
- YAML anchors for reusable values

## Prerequisites

- Python 3.7+
- Netcup account with API access enabled
- API credentials from the Netcup Customer Control Panel

## Installation

### From source

```bash
git clone https://github.com/noahpeeters/netcup-dns-manager.git
cd netcup-dns-manager
pip install -e .
```

### Using pip

```bash
pip install https://github.com/noahpeeters/netcup-dns-manager/archive/main.zip
```

## Getting API Credentials

1. Login to [Netcup Customer Control Panel](https://www.customercontrolpanel.de)
2. Navigate to "Master Data" → "API"
3. Create a new API key and password
4. Note your customer number

## Configuration

Create a YAML configuration file (see [conf/netcup_sample.yml](conf/netcup_sample.yml) for an example):

```yaml
accessKey:
  netcup:
    api_key: "your-api-key"
    api_password: "your-api-password"
    customer_id: "123456"
    debug: false

dns:
  - domain: "example.com"
    ttl: 3600          # optional: zone-wide TTL (see note below)
    records:
      - rr: "@"
        type: A
        value: "93.184.216.34"
      - rr: www
        type: CNAME
        value: "example.com."
```

> **TTL is a zone-wide setting at Netcup, not per record.** Set `ttl:` on the
> domain (zone) level; it is applied via the `updateDnsZone` API. A `ttl:` on an
> individual record is ignored (Netcup's record API has no TTL field). If you omit
> `ttl:` on a domain, the existing zone TTL is left untouched. Netcup enforces a
> minimum of 300 seconds.

## Usage

### Show current DNS status

```bash
netcup-dns-manager status /path/to/config.yml
```

### Update DNS records

```bash
netcup-dns-manager update /path/to/config.yml
```

## Supported Record Types

- **A**: IPv4 address
- **AAAA**: IPv6 address
- **CNAME**: Canonical name (alias)
- **MX**: Mail exchange
- **TXT**: Text records (SPF, DKIM, verification, etc.)
- **NS**: Name server
- **SRV**: Service record
- And more...

## Configuration Examples

### Multiple A records
```yaml
- rr: "@"
  type: A
  value:
    - "185.199.108.153"
    - "185.199.109.153"
```

### MX records with priority
```yaml
- rr: "@"
  type: MX
  value:
    - value: "mail1.example.com."
      mxpref: 10
    - value: "mail2.example.com."
      mxpref: 20
```

### Using YAML anchors
```yaml
melon: &melon "server.example.com."

records:
  - rr: cloud
    type: CNAME
    value: *melon
  - rr: mail
    type: CNAME
    value: *melon
```

## Important Notes

- Always use fully qualified domain names (FQDN) with a trailing dot for CNAME and MX values
- The tool will preserve existing records not defined in your configuration
- Use the `debug: true` flag in configuration to see API requests/responses
- Always verify changes with `status` command before running `update`

## License

MIT