"""
Load Balancing Module for SECD System
Handles large-scale concurrent exam sessions with round-robin and least-connection strategies
"""

import threading
from datetime import datetime
from typing import List, Dict, Optional

class LoadBalancer:
    """
    Simple load balancer for distributing exam sessions across multiple backend instances
    Supports round-robin and least-connection strategies
    """
    
    def __init__(self, strategy: str = "round_robin"):
        """
        Initialize load balancer
        
        Args:
            strategy: "round_robin" or "least_connections"
        """
        self.strategy = strategy
        self.servers: List[Dict] = []
        self.current_index = 0
        self.lock = threading.Lock()
        
    def add_server(self, server_id: str, host: str, port: int, capacity: int = 100):
        """
        Add a backend server to the pool
        
        Args:
            server_id: Unique identifier for the server
            host: Server hostname/IP
            port: Server port
            capacity: Maximum concurrent connections
        """
        with self.lock:
            self.servers.append({
                "id": server_id,
                "host": host,
                "port": port,
                "capacity": capacity,
                "active_connections": 0,
                "total_requests": 0,
                "status": "active",
                "last_health_check": datetime.now()
            })
    
    def remove_server(self, server_id: str):
        """Remove a server from the pool"""
        with self.lock:
            self.servers = [s for s in self.servers if s["id"] != server_id]
    
    def get_next_server(self) -> Optional[Dict]:
        """
        Get the next available server based on strategy
        
        Returns:
            Server dict or None if no servers available
        """
        with self.lock:
            active_servers = [s for s in self.servers if s["status"] == "active"]
            
            if not active_servers:
                return None
            
            if self.strategy == "round_robin":
                return self._round_robin(active_servers)
            elif self.strategy == "least_connections":
                return self._least_connections(active_servers)
            else:
                return self._round_robin(active_servers)
    
    def _round_robin(self, servers: List[Dict]) -> Dict:
        """Round-robin selection"""
        server = servers[self.current_index % len(servers)]
        self.current_index = (self.current_index + 1) % len(servers)
        return server
    
    def _least_connections(self, servers: List[Dict]) -> Dict:
        """Select server with least active connections"""
        return min(servers, key=lambda s: s["active_connections"] / s["capacity"])
    
    def acquire_connection(self, server_id: str):
        """Increment active connection count for a server"""
        with self.lock:
            for server in self.servers:
                if server["id"] == server_id:
                    server["active_connections"] += 1
                    server["total_requests"] += 1
                    break
    
    def release_connection(self, server_id: str):
        """Decrement active connection count for a server"""
        with self.lock:
            for server in self.servers:
                if server["id"] == server_id:
                    server["active_connections"] = max(0, server["active_connections"] - 1)
                    break
    
    def update_server_status(self, server_id: str, status: str):
        """Update server status (active/inactive/maintenance)"""
        with self.lock:
            for server in self.servers:
                if server["id"] == server_id:
                    server["status"] = status
                    server["last_health_check"] = datetime.now()
                    break
    
    def get_stats(self) -> Dict:
        """Get load balancer statistics"""
        with self.lock:
            total_capacity = sum(s["capacity"] for s in self.servers)
            total_active = sum(s["active_connections"] for s in self.servers)
            total_requests = sum(s["total_requests"] for s in self.servers)
            
            return {
                "total_servers": len(self.servers),
                "active_servers": len([s for s in self.servers if s["status"] == "active"]),
                "total_capacity": total_capacity,
                "active_connections": total_active,
                "utilization_percent": round((total_active / total_capacity * 100) if total_capacity > 0 else 0, 2),
                "total_requests": total_requests,
                "strategy": self.strategy,
                "servers": self.servers.copy()
            }
    
    def health_check(self) -> List[Dict]:
        """
        Perform health check on all servers
        Returns list of servers with health status
        """
        health_status = []
        with self.lock:
            for server in self.servers:
                is_healthy = (
                    server["status"] == "active" and
                    server["active_connections"] < server["capacity"]
                )
                health_status.append({
                    "id": server["id"],
                    "host": f"{server['host']}:{server['port']}",
                    "healthy": is_healthy,
                    "load_percent": round(
                        (server["active_connections"] / server["capacity"] * 100) if server["capacity"] > 0 else 0,
                        2
                    ),
                    "status": server["status"]
                })
        return health_status


# Global load balancer instance
_load_balancer_instance: Optional[LoadBalancer] = None

def get_load_balancer() -> LoadBalancer:
    """Get or create global load balancer instance"""
    global _load_balancer_instance
    if _load_balancer_instance is None:
        _load_balancer_instance = LoadBalancer(strategy="round_robin")
        # Add default localhost server
        _load_balancer_instance.add_server(
            server_id="primary",
            host="localhost",
            port=5000,
            capacity=100
        )
    return _load_balancer_instance

def configure_load_balancer(strategy: str, servers: List[Dict]):
    """
    Configure load balancer with servers
    
    Args:
        strategy: "round_robin" or "least_connections"
        servers: List of server configs with id, host, port, capacity
    """
    global _load_balancer_instance
    _load_balancer_instance = LoadBalancer(strategy=strategy)
    for server in servers:
        _load_balancer_instance.add_server(
            server_id=server["id"],
            host=server["host"],
            port=server["port"],
            capacity=server.get("capacity", 100)
        )
