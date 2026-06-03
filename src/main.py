#!/usr/bin/env python
# coding=utf-8

import sys
import yaml
import argparse
from typing import Dict, List, Any
from dns_ops import NetcupDnsOps


def load_config(config_path: str) -> Dict[str, Any]:
    """Load configuration from YAML file"""
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)


def get_record_value(record_config: Dict[str, Any]) -> str:
    """Get the value from a record configuration"""
    value = record_config.get('value', '')
    
    # Handle MX records with priority
    if isinstance(value, list):
        # For multiple values (like multiple A records or MX records)
        return value
    elif isinstance(value, dict):
        # For MX records with priority
        return value.get('value', '')
    else:
        return str(value)


def format_record_display(hostname: str, record_type: str, value: Any, domain: str) -> str:
    """Format a DNS record for display"""
    # Handle hostname display
    if hostname == '@':
        display_name = f"@.{domain}"
    else:
        display_name = f"{hostname}.{domain}"
    
    # Handle value display
    if isinstance(value, list):
        # Multiple values
        formatted_values = []
        for v in value:
            if isinstance(v, dict):
                # MX record with priority
                formatted_values.append(v.get('value', 'nil'))
            else:
                formatted_values.append(str(v))
        value_str = ', '.join(formatted_values)
    elif value:
        value_str = str(value)
    else:
        value_str = 'nil'
    
    return f"[{record_type}] {display_name} -> {value_str}"


def show_status(config: Dict[str, Any]):
    """Show current DNS status for all configured domains"""
    api_config = config['accessKey']['netcup']
    
    with NetcupDnsOps(
        api_key=api_config['api_key'],
        api_password=api_config['api_password'],
        customer_id=api_config['customer_id'],
        debug=api_config.get('debug', False)
    ) as api:
        
        for domain_config in config.get('dns', []):
            domain = domain_config['domain']
            print(f"\nDomain: {domain}")
            print("-" * 40)
            
            try:
                try:
                    zone = api.get_dns_zone(domain)
                    print(f"zone TTL: {zone.get('ttl', '?')}")
                except Exception as e:
                    print(f"zone TTL: error ({e})")

                current_records = api.get_domain_records(domain)

                # Sort records by hostname and type for better readability
                current_records.sort(key=lambda x: (x.get('hostname', ''), x.get('type', '')))
                
                # Show all current records from Netcup
                for record in current_records:
                    hostname = record.get('hostname', '@')
                    record_type = record.get('type', 'A')
                    destination = record.get('destination', 'nil')
                    priority = record.get('priority', '')
                    
                    # Add priority info for MX records
                    if record_type == 'MX' and priority and priority != '0':
                        destination = f"{destination} (priority: {priority})"
                    
                    print(f"status now {format_record_display(hostname, record_type, destination, domain)}")
                    
            except Exception as e:
                print(f"Error getting records for {domain}: {e}")


def update_dns(config: Dict[str, Any], dry_run: bool = False, skip_confirm: bool = False):
    """Update DNS records based on configuration"""
    api_config = config['accessKey']['netcup']
    
    with NetcupDnsOps(
        api_key=api_config['api_key'],
        api_password=api_config['api_password'],
        customer_id=api_config['customer_id'],
        debug=api_config.get('debug', False)
    ) as api:
        
        for domain_config in config.get('dns', []):
            domain = domain_config['domain']
            if dry_run:
                print(f"\n[DRY RUN] Domain: {domain}")
            else:
                print(f"\nUpdating domain: {domain}")
            print("-" * 40)
            
            try:
                # Get current records
                current_records = api.get_domain_records(domain)

                # Zone-wide TTL (netcup has no per-record TTL; it's a zone setting)
                desired_ttl = domain_config.get('ttl')
                if desired_ttl is not None:
                    zone = api.get_dns_zone(domain)
                    current_ttl = int(zone.get('ttl', 0))
                    if current_ttl != int(desired_ttl):
                        print(f"  {'Would change' if dry_run else 'Changing'} zone TTL: {current_ttl} -> {desired_ttl}")
                        if not dry_run:
                            if skip_confirm or input(f"  Set TTL for {domain} to {desired_ttl}? (y/N): ").lower() == 'y':
                                api.update_dns_zone(domain, int(desired_ttl))
                                print(f"  ✓ Zone TTL set to {desired_ttl}")
                            else:
                                print(f"  ⚠ Skipped TTL change for {domain}")
                    else:
                        print(f"  ✓ Zone TTL already {current_ttl}")

                # Create new record set based on configuration
                new_records = []
                configured_records = set()  # Track what's in the config
                
                # Counters for summary
                preserved_count = 0
                added_count = 0
                removed_count = 0
                
                # Process configured records
                for record_config in domain_config.get('records', []):
                    hostname = record_config.get('rr', '@')
                    record_type = record_config.get('type', 'A')
                    values = record_config.get('value', '')

                    # Handle different value formats
                    if not isinstance(values, list):
                        values = [values]
                    
                    for value in values:
                        # Handle MX records with priority
                        if isinstance(value, dict):
                            destination = value.get('value', '')
                            priority = value.get('mxpref', 10)
                        else:
                            destination = str(value)
                            priority = 0 if record_type != 'MX' else 10
                        
                        # Check if this exact record exists online
                        existing = next((r for r in current_records 
                                        if r.get('hostname') == hostname 
                                        and r.get('type') == record_type 
                                        and r.get('destination') == destination), None)
                        
                        new_record = {
                            "hostname": hostname,
                            "type": record_type,
                            "destination": destination,
                            "priority": str(priority),
                            "deleterecord": False,
                            "state": "yes"
                        }
                        
                        # Add ID if it exists in the existing record (needed for updates)
                        if existing and 'id' in existing:
                            new_record['id'] = existing['id']
                        new_records.append(new_record)
                        configured_records.add((hostname, record_type, destination))
                        
                        if existing:
                            print(f"  Preserving: {format_record_display(hostname, record_type, destination, domain)}")
                            preserved_count += 1
                        else:
                            print(f"  {'Would add' if dry_run else 'Adding'}: {format_record_display(hostname, record_type, destination, domain)}")
                            added_count += 1
                
                # Check for records to remove (exist online but not in config)
                for record in current_records:
                    hostname = record.get('hostname', '@')
                    record_type = record.get('type', 'A')
                    destination = record.get('destination', '')
                    
                    if (hostname, record_type, destination) not in configured_records:
                        # This record should be removed
                        print(f"  {'Would remove' if dry_run else 'Removing'}: {format_record_display(hostname, record_type, destination, domain)}")
                        removed_count += 1
                        if not dry_run:
                            # Mark for deletion in the actual update
                            delete_record = {
                                "hostname": hostname,
                                "type": record_type,
                                "destination": destination,
                                "priority": record.get('priority', '0'),
                                "deleterecord": True,
                                "state": "yes"
                            }
                            # Include the record ID if available (required for deletion)
                            if 'id' in record:
                                delete_record['id'] = record['id']
                            new_records.append(delete_record)
                
                # Show summary
                print(f"\n  📊 Summary: {preserved_count} preserved, {added_count} to add, {removed_count} to remove")
                
                # Update all records
                if dry_run:
                    print(f"  ⚠ [DRY RUN] No changes made")
                else:
                    # Check if there are any changes
                    if added_count == 0 and removed_count == 0:
                        print(f"  ✓ No changes needed for {domain}")
                    else:
                        # Ask for confirmation for this domain if not skipped
                        if not skip_confirm:
                            response = input(f"\n  Update {domain}? (y/N): ")
                            if response.lower() != 'y':
                                print(f"  ⚠ Skipped updating {domain}")
                                continue
                        
                        api.update_domain_records(domain, new_records)
                        print(f"  ✓ Successfully updated {domain}")
                
            except Exception as e:
                print(f"  ✗ Error {'checking' if dry_run else 'updating'} {domain}: {e}")


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description='Netcup DNS Manager - Manage your Netcup DNS records',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  status    Show current DNS status
  dryrun    Preview changes without applying them
  update    Load DNS config from local, flush local config to Netcup

Example:
  netcup-dns-manager status config.yml
  
  
  
  netcup-dns-manager dryrun config.yml
  netcup-dns-manager update config.yml
  netcup-dns-manager update config.yml -y  # Skip confirmation
        """
    )
    
    parser.add_argument('command', choices=['status', 'dryrun', 'update'],
                       help='Command to execute')
    parser.add_argument('config', help='Path to DNS configuration file')
    parser.add_argument('-y', '--yes', action='store_true',
                       help='Skip confirmation prompt for update command')
    
    args = parser.parse_args()
    
    try:
        config = load_config(args.config)
        
        if args.command == 'status':
            show_status(config)
        elif args.command == 'dryrun':
            update_dns(config, dry_run=True)
        elif args.command == 'update':
            update_dns(config, dry_run=False, skip_confirm=args.yes)
                
    except FileNotFoundError:
        print(f"Error: Configuration file '{args.config}' not found")
        sys.exit(1)
    except yaml.YAMLError as e:
        print(f"Error parsing YAML configuration: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()