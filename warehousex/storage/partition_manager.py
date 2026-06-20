"""
partition_manager.py
--------------------
Manages partition-to-node assignment using consistent hashing,
supports rebalancing when nodes are added, and simulates node failure.
"""

import hashlib
import logging
from typing import Dict, List

from warehousex.config import NUM_STORAGE_NODES

logger = logging.getLogger("warehousex.storage.partition_manager")


class PartitionManager:
    """
    Tracks which storage nodes own which partitions.
    Uses hash-based distribution to assign partitions to nodes.
    """

    def __init__(self, num_nodes: int = NUM_STORAGE_NODES):
        self.nodes: List[str] = [f"node-{i}" for i in range(num_nodes)]
        self.failed_nodes: List[str] = []
        # partition_key -> [primary_node, replica_node, ...]
        self.assignments: Dict[str, List[str]] = {}
        logger.info("PartitionManager initialised with %d nodes.", num_nodes)

    # ── Assignment ─────────────────────────────────────────────────────────────

    def _hash_key(self, key: str) -> int:
        return int(hashlib.md5(key.encode()).hexdigest(), 16)

    def assign_partition(self, table_name: str, partition_key: str,
                         replication_factor: int = 2) -> List[str]:
        """
        Assign a partition to `replication_factor` healthy nodes.
        Returns the list of assigned node IDs.
        """
        healthy = [n for n in self.nodes if n not in self.failed_nodes]
        if not healthy:
            raise RuntimeError("No healthy storage nodes available.")

        composite_key = f"{table_name}:{partition_key}"
        h = self._hash_key(composite_key)
        primary_idx = h % len(healthy)

        assigned = []
        for i in range(min(replication_factor, len(healthy))):
            assigned.append(healthy[(primary_idx + i) % len(healthy)])

        self.assignments[composite_key] = assigned
        logger.debug("Assigned partition '%s' -> %s", composite_key, assigned)
        return assigned

    def get_node_for_partition(self, table_name: str, partition_key: str) -> List[str]:
        """Return the nodes currently assigned to a partition."""
        key = f"{table_name}:{partition_key}"
        return self.assignments.get(key, [])

    # ── Cluster management ─────────────────────────────────────────────────────

    def add_node(self, node_id: str = None) -> str:
        """Add a new storage node and trigger rebalancing."""
        if node_id is None:
            node_id = f"node-{len(self.nodes)}"
        if node_id not in self.nodes:
            self.nodes.append(node_id)
            logger.info("Node '%s' added to cluster.", node_id)
        self._rebalance()
        return node_id

    def _rebalance(self):
        """Reassign a fraction of partitions to the newly added node."""
        healthy = [n for n in self.nodes if n not in self.failed_nodes]
        reassigned = 0
        for key in list(self.assignments.keys()):
            h = self._hash_key(key)
            new_primary = healthy[h % len(healthy)]
            if new_primary not in self.assignments[key]:
                self.assignments[key][0] = new_primary
                reassigned += 1
        logger.info("Rebalance complete. %d partitions reassigned.", reassigned)

    def simulate_node_failure(self, node_id: str) -> List[str]:
        """
        Mark a node as failed.
        Returns the list of partition keys affected and their replica nodes.
        """
        if node_id not in self.failed_nodes:
            self.failed_nodes.append(node_id)
        affected = []
        for key, nodes in self.assignments.items():
            if node_id in nodes:
                replicas = [n for n in nodes if n != node_id]
                affected.append({"partition": key, "replicas": replicas})
        logger.warning("Node '%s' marked failed. %d partitions affected.",
                       node_id, len(affected))
        return affected

    def recover_node(self, node_id: str):
        """Mark a previously failed node as healthy again."""
        if node_id in self.failed_nodes:
            self.failed_nodes.remove(node_id)
            logger.info("Node '%s' recovered.", node_id)

    def get_cluster_status(self) -> dict:
        """Return per-node partition counts and health status."""
        counts: Dict[str, int] = {n: 0 for n in self.nodes}
        for nodes in self.assignments.values():
            for n in nodes:
                if n in counts:
                    counts[n] += 1
        return {
            "nodes": self.nodes,
            "failed_nodes": self.failed_nodes,
            "healthy_nodes": [n for n in self.nodes if n not in self.failed_nodes],
            "partition_counts": counts,
            "total_partitions": len(self.assignments),
        }
