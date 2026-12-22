import json
import os

import numpy as np

CHALLENGE = os.path.join("challenge-roadef-2026-v1.1.0 (1)", "challenge-roadef-2026-v1.1.0", "setA")


def find_dataset():
    """Looks for set A in SRTE_DATA, inside the project, and next to the project or the folders above it."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    places = [os.environ.get("SRTE_DATA", ""), os.path.join(root, "data", "setA"), os.path.join(root, "setA")]
    up = root
    for _ in range(3):
        up = os.path.dirname(up)
        places += [os.path.join(up, CHALLENGE), os.path.join(up, "setA")]
    for p in places:
        if p and os.path.isfile(os.path.join(p, "setA-01-net.json")):
            return p
    return None


class Instance:
    def __init__(self, name, net, tm, scenario):
        self.name = name
        nodes = net["nodes"]
        self.node_ids = [nd["id"] for nd in nodes]
        self.node_index = {nid: i for i, nid in enumerate(self.node_ids)}
        self.n = len(nodes)

        links = sorted(net["links"], key=lambda l: l["id"])
        self.m = len(links)
        self.link_ids = [l["id"] for l in links]
        self.tail = np.array([self.node_index[l["from"]] for l in links], dtype=np.int64)
        self.head = np.array([self.node_index[l["to"]] for l in links], dtype=np.int64)
        self.weight = np.array([float(l["metric"]) for l in links])
        self.cap = np.array([float(l["capacity"]) for l in links])
        self.arc_of = {(int(a), int(b)): i for i, (a, b) in enumerate(zip(self.tail, self.head))}

        self.h = int(tm["num_time_slots"])
        dem = tm["demands"]
        self.k = len(dem)
        self.src = np.array([self.node_index[d["s"]] for d in dem], dtype=np.int64)
        self.dst = np.array([self.node_index[d["t"]] for d in dem], dtype=np.int64)
        self.vol = np.array([[float(x) for x in d["v"]] for d in dem]).reshape(self.k, self.h)

        self.max_segments = int(scenario["max_segments"])
        self.budget = [0] * self.h
        for b in scenario.get("budget", []):
            self.budget[int(b["t"])] = int(b["value"])
        link_pos = {lid: i for i, lid in enumerate(self.link_ids)}
        self.down = [set() for _ in range(self.h)]
        for iv in scenario.get("interventions", []):
            for lid in iv["links"]:
                self.down[int(iv["t"])].add(link_pos[lid])

        self.up = np.ones((self.h, self.m), dtype=bool)
        for t in range(self.h):
            for a in self.down[t]:
                self.up[t, a] = False

    @classmethod
    def load(cls, prefix):
        with open(prefix + "-net.json") as f:
            net = json.load(f)
        with open(prefix + "-tm.json") as f:
            tm = json.load(f)
        with open(prefix + "-scenario.json") as f:
            sc = json.load(f)
        return cls(os.path.basename(prefix), net, tm, sc)

    @classmethod
    def from_files(cls, net_file, tm_file, sc_file, name="instance"):
        with open(net_file) as f:
            net = json.load(f)
        with open(tm_file) as f:
            tm = json.load(f)
        with open(sc_file) as f:
            sc = json.load(f)
        return cls(name, net, tm, sc)

    def with_budget(self, value):
        clone = object.__new__(Instance)
        clone.__dict__.update(self.__dict__)
        clone.budget = [0] + [int(value)] * (self.h - 1)
        return clone

    def summary(self):
        return {
            "name": self.name, "routers": self.n, "links": self.m, "demands": self.k,
            "time_steps": self.h, "budget": self.budget[1:] if self.h > 1 else [],
            "links_down": [len(d) for d in self.down], "max_segments": self.max_segments,
        }
