import sys
import numpy as np
from collections import defaultdict
sys.path.append(r"E:\\LSE\\experiments")
import organism_wrapper as ow

# Enhanced state wrapper: phase-aware + configurable feedback bins
class EnhancedStateOrganism(ow.OrganismWrapper):
    def __init__(self, n_fb_bins=9, n_phase_bins=3, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.n_fb_bins = n_fb_bins
        self.n_phase_bins = n_phase_bins
        self.n_states = n_fb_bins * n_phase_bins
        self.Q = []
        self.visits = []
        for i in range(ow.N_DECISIONS):
            if self.conditioning and i > 0:
                n_upstream = ow.DECISION_SIZES[i-1]
                self.Q.append(np.zeros((self.n_states, n_upstream, ow.DECISION_SIZES[i])))
                self.visits.append(np.zeros((self.n_states, n_upstream, ow.DECISION_SIZES[i])))
            else:
                self.Q.append(np.zeros((self.n_states, ow.DECISION_SIZES[i])))
                self.visits.append(np.zeros((self.n_states, ow.DECISION_SIZES[i])))

    def _feedback_to_bin(self, fb):
        edges = np.linspace(-0.3, 1.0, self.n_fb_bins + 1)
        b = np.searchsorted(edges, fb, side='right') - 1
        return int(np.clip(b, 0, self.n_fb_bins - 1))

    def _phase_bin(self):
        # early/mid/late by normalized turn within typical 500-turn session
        t = self.turn
        if t < 100:
            return 0
        if t < 250:
            return 1
        return 2

    def _feedback_to_state(self, feedback):
        return self._phase_bin() * self.n_fb_bins + self._feedback_to_bin(feedback)


def conf_row(row):
    return float(np.max(row) - np.mean(row))

def home_state_conf(table):
    # confidence-based home state (state where action preference is sharpest)
    if table.ndim == 2:
        vals = [conf_row(table[s]) for s in range(table.shape[0])]
    else:
        vals = []
        for s in range(table.shape[0]):
            vals.append(float(np.mean([conf_row(table[s,u]) for u in range(table.shape[1])])))
    return int(np.argmax(vals))

def state_signature(table):
    # state-level confidence profile used for clustering tables
    if table.ndim == 2:
        vals = np.array([conf_row(table[s]) for s in range(table.shape[0])], dtype=float)
    else:
        vals = np.array([
            np.mean([conf_row(table[s,u]) for u in range(table.shape[1])])
            for s in range(table.shape[0])
        ], dtype=float)
    z = (vals - vals.mean()) / (vals.std() + 1e-9)
    return z

def kmeans(X, k, n_init=80, max_iter=200, seed=7):
    rng = np.random.RandomState(seed)
    best = None
    n = len(X)
    for _ in range(n_init):
        C = X[rng.choice(n, k, replace=False)].copy()
        labels = np.zeros(n, dtype=int)
        for _ in range(max_iter):
            d = ((X[:,None,:]-C[None,:,:])**2).sum(axis=2)
            new_labels = np.argmin(d, axis=1)
            if np.all(new_labels == labels):
                break
            labels = new_labels
            for ci in range(k):
                pts = X[labels == ci]
                if len(pts):
                    C[ci] = pts.mean(axis=0)
        inertia = float(np.sum((X - C[labels])**2))
        if best is None or inertia < best[0]:
            best = (inertia, labels.copy(), C.copy())
    return best

def silhouette(X, labels):
    n = len(X)
    if len(set(labels)) < 2:
        return -1.0
    D = np.sqrt(((X[:,None,:]-X[None,:,:])**2).sum(axis=2))
    s = []
    for i in range(n):
        own = [j for j in range(n) if labels[j]==labels[i] and j!=i]
        a = np.mean([D[i,j] for j in own]) if own else 0.0
        b = min(np.mean([D[i,j] for j in range(n) if labels[j]==c]) for c in set(labels) if c!=labels[i])
        s.append((b-a)/max(a,b,1e-9))
    return float(np.mean(s))

rng = np.random.RandomState(42)
users = ow.make_user_types(rng)
user_names = [u for u in users.keys() if u != 'shifter']
N_SEEDS = 30
N_TURNS = 500

# Collect per-table home states and signatures across runs
homes = []
pair_same = np.zeros((ow.N_DECISIONS, ow.N_DECISIONS), dtype=float)
run_count = 0
sig_accum = np.zeros((ow.N_DECISIONS, 27), dtype=float)

for uname in user_names:
    for seed in range(N_SEEDS):
        w = EnhancedStateOrganism(
            n_fb_bins=9,
            n_phase_bins=3,
            feedback_mode='factored',
            conditioning=True,
        )
        ow.run_session(w, users[uname], N_TURNS, seed)

        hs = [home_state_conf(q) for q in w.Q]
        homes.append(hs)

        for i in range(ow.N_DECISIONS):
            sig_accum[i] += state_signature(w.Q[i])
            for j in range(ow.N_DECISIONS):
                pair_same[i, j] += 1.0 if hs[i] == hs[j] else 0.0
        run_count += 1

homes = np.array(homes)
pair_same /= run_count
avg_sig = sig_accum / run_count

# Diversity of centers per run
uniq = [len(set(x)) for x in homes]
vals, cnts = np.unique(uniq, return_counts=True)
print('ENHANCED_STATE RUNS', run_count)
print('UNIQUE_HOME_STATES_PER_RUN', {int(v): int(c) for v, c in zip(vals, cnts)})
print('MEAN_UNIQUE_HOME_STATES', float(np.mean(uniq)))

# per table dominant home-state frequency
print('TABLE_DOMINANT_HOME_RATE')
for i,name in enumerate(ow.DECISION_NAMES):
    vc = np.bincount(homes[:,i], minlength=27)
    dom = int(np.argmax(vc))
    print(f'{name} dominant_state={dom} freq={vc[dom]}/{run_count} ({vc[dom]/run_count:.3f})')

# Pairwise same-home matrix summary
print('PAIRWISE_SAME_HOME_RATE (upper triangle)')
for i in range(ow.N_DECISIONS):
    for j in range(i+1, ow.N_DECISIONS):
        print(f'{ow.DECISION_NAMES[i]}-{ow.DECISION_NAMES[j]} {pair_same[i,j]:.3f}')

# Cluster the 6 tables by averaged state signatures
X = avg_sig
best = None
for k in range(2,6):
    inertia, labels, centers = kmeans(X, k)
    sil = silhouette(X, labels)
    print(f'K={k} inertia={inertia:.5f} silhouette={sil:.4f} labels={labels.tolist()}')
    if best is None or sil > best[1]:
        best = (k, sil, labels)

k, sil, labels = best
print('BEST_K_BY_SILHOUETTE', int(k), 'SIL', round(float(sil),4))
for cid in sorted(set(labels)):
    members = [ow.DECISION_NAMES[i] for i,l in enumerate(labels) if l==cid]
    print('CLUSTER', int(cid), members)

# Phase-level confidence summaries per table
print('PHASE_CONFIDENCE_PATTERN')
for i,name in enumerate(ow.DECISION_NAMES):
    sig = avg_sig[i]
    e = float(np.mean(sig[0:9]))
    m = float(np.mean(sig[9:18]))
    l = float(np.mean(sig[18:27]))
    trend = 'up' if (l - e) > 0.15 else ('down' if (l - e) < -0.15 else 'flat')
    print(f'{name} early={e:.3f} mid={m:.3f} late={l:.3f} trend={trend}')
