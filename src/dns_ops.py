#!/usr/bin/env python
# coding=utf-8

import requests
import json
from typing import List, Dict, Any, Optional


class NetcupApiError(Exception):
    """A Netcup API call returned status "error"."""

    # Returned by infoDnsRecords when the zone exists but holds no records at all
    # (e.g. a freshly registered domain). Not an error for our purposes.
    ZONE_WITHOUT_RECORDS = 5029

    def __init__(self, action: str, response_data: Dict[str, Any]):
        self.action = action
        self.statuscode = response_data.get("statuscode")
        self.shortmessage = response_data.get("shortmessage", "")
        self.longmessage = response_data.get("longmessage", "Unknown error")
        super().__init__(f"API Error: {self.longmessage}")


class NetcupDnsOps:
    def __init__(self, api_key: str, api_password: str, customer_id: str, debug: bool = False):
        self.api_url = "https://ccp.netcup.net/run/webservice/servers/endpoint.php?JSON"
        self.api_key = api_key
        self.api_password = api_password
        self.customer_id = customer_id
        self.debug = debug
        self.session_id = None
        
    def _make_request(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Make a request to the Netcup API"""
        request_data = {
            "action": action,
            "param": params
        }
        
        if self.debug:
            print(f"Request: {json.dumps(request_data, indent=2)}")
        
        response = requests.post(self.api_url, json=request_data)
        response_data = response.json()
        
        if self.debug:
            print(f"Response: {json.dumps(response_data, indent=2)}")
        
        if response_data.get("status") != "success":
            raise NetcupApiError(action, response_data)
        
        return response_data.get("responsedata", {})
    
    def login(self):
        """Login to the Netcup API and get a session ID"""
        params = {
            "customernumber": self.customer_id,
            "apikey": self.api_key,
            "apipassword": self.api_password
        }
        
        response_data = self._make_request("login", params)
        self.session_id = response_data.get("apisessionid")
        
        if not self.session_id:
            raise Exception("Failed to get session ID from login")
        
        return self.session_id
    
    def logout(self):
        """Logout from the Netcup API"""
        if not self.session_id:
            return
        
        params = {
            "customernumber": self.customer_id,
            "apikey": self.api_key,
            "apisessionid": self.session_id
        }
        
        self._make_request("logout", params)
        self.session_id = None
    
    def get_domain_records(self, domain: str) -> List[Dict[str, Any]]:
        """Get all DNS records for a domain"""
        if not self.session_id:
            self.login()
        
        params = {
            "domainname": domain,
            "customernumber": self.customer_id,
            "apikey": self.api_key,
            "apisessionid": self.session_id
        }
        
        try:
            response_data = self._make_request("infoDnsRecords", params)
            return response_data.get("dnsrecords", [])
        except NetcupApiError as e:
            if e.statuscode == NetcupApiError.ZONE_WITHOUT_RECORDS:
                # Zone exists but is still empty (freshly registered domain).
                # Only treat it as empty if the zone itself is really there --
                # otherwise the caller would silently create records nowhere.
                self.get_dns_zone(domain)
                return []
            # If session error, try to re-login once
            if "session" in str(e).lower():
                self.session_id = None
                self.login()
                params["apisessionid"] = self.session_id
                response_data = self._make_request("infoDnsRecords", params)
                return response_data.get("dnsrecords", [])
            raise
    
    def get_dns_zone(self, domain: str) -> Dict[str, Any]:
        """Get the zone settings (name, ttl, serial, refresh, retry, expire, dnssecstatus)"""
        if not self.session_id:
            self.login()

        params = {
            "domainname": domain,
            "customernumber": self.customer_id,
            "apikey": self.api_key,
            "apisessionid": self.session_id
        }

        try:
            return self._make_request("infoDnsZone", params)
        except Exception as e:
            # If session error, try to re-login once
            if "session" in str(e).lower():
                self.session_id = None
                self.login()
                params["apisessionid"] = self.session_id
                return self._make_request("infoDnsZone", params)
            raise

    def update_dns_zone(self, domain: str, ttl: int) -> bool:
        """Set the zone-wide TTL. Reads the current zone first so SOA timing
        (serial/refresh/retry/expire) and dnssecstatus are preserved."""
        zone = self.get_dns_zone(domain)
        zone["ttl"] = str(ttl)

        params = {
            "domainname": domain,
            "customernumber": self.customer_id,
            "apikey": self.api_key,
            "apisessionid": self.session_id,
            "dnszone": zone
        }

        try:
            self._make_request("updateDnsZone", params)
            return True
        except Exception as e:
            # If session error, try to re-login once
            if "session" in str(e).lower():
                self.session_id = None
                self.login()
                params["apisessionid"] = self.session_id
                self._make_request("updateDnsZone", params)
                return True
            raise

    def update_domain_records(self, domain: str, records: List[Dict[str, Any]]) -> bool:
        """Update all DNS records for a domain"""
        if not self.session_id:
            self.login()
        
        params = {
            "domainname": domain,
            "customernumber": self.customer_id,
            "apikey": self.api_key,
            "apisessionid": self.session_id,
            "dnsrecordset": {
                "dnsrecords": records
            }
        }
        
        try:
            response_data = self._make_request("updateDnsRecords", params)
            return True
        except Exception as e:
            # If session error, try to re-login once
            if "session" in str(e).lower():
                self.session_id = None
                self.login()
                params["apisessionid"] = self.session_id
                response_data = self._make_request("updateDnsRecords", params)
                return True
            raise
    
    def add_domain_record(self, domain: str, hostname: str, record_type: str, 
                         destination: str, priority: Optional[int] = None, 
                         ttl: int = 3600) -> bool:
        """Add a single DNS record to a domain"""
        records = self.get_domain_records(domain)
        
        new_record = {
            "hostname": hostname,
            "type": record_type,
            "destination": destination,
            "priority": str(priority) if priority else "0",
            "deleterecord": False,
            "state": "yes"
        }
        
        records.append(new_record)
        return self.update_domain_records(domain, records)
    
    def delete_domain_record(self, domain: str, hostname: str, record_type: str, 
                           destination: str) -> bool:
        """Delete a specific DNS record from a domain"""
        records = self.get_domain_records(domain)
        
        updated_records = []
        found = False
        
        for record in records:
            if (record.get("hostname") == hostname and 
                record.get("type") == record_type and 
                record.get("destination") == destination):
                record["deleterecord"] = True
                found = True
            updated_records.append(record)
        
        if not found:
            raise Exception(f"Record not found: {hostname} {record_type} {destination}")
        
        return self.update_domain_records(domain, updated_records)
    
    def __enter__(self):
        """Context manager entry"""
        self.login()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.logout()