"""Hand-computed toy example for fbloop.metrics (3 users, 6 items).

Let L = 1/log2(3) = 0.63093 (rank-2 discount); rank-3 discount = 1/log2(4) = 0.5.

Catalog items 1..6: pop = 4,3,2,1,1,1 (sum 12), n_users_train = 5 -> phi = .8,.6,.4,.2,.2,.2.
Head = smallest prefix with cumsum(pop) >= 20% of 12 -> {1}; tail = {2..6}.
users.arp_profile = .5,.3,.4 (mean .4); arp_profile_org = .2 each (mean .2).

Targets (item: n_ev / organic?):  u1: 1 (3, no), 3 (1, org)            |T|=2, official 4
                                  u2: 2 (1, org), 6 (1, org), 4 (2, org) |T|=3, official 4
                                  u3: 5 (2, no), 99 (1, no; not in catalog) |T|=2, official 3
Recs K=3:  u1: 1,2,3   u2: 3,2,4   u3: 5,6,2
Hits: u1 ranks 1,3 | u2 ranks 2,3 | u3 rank 1.

NDCG@2: u1 1/(1+L), u2 L/(1+L), u3 1/(1+L) -> mean (2+L)/(3(1+L)).   Recall@2: 1/2 each -> 1/2.
NDCG@3: u1 1.5/(1+L), u2 (L+.5)/(1.5+L), u3 1/(1+L).   Recall@3: 2/2, 2/3, 1/2 -> 13/18.
Coverage@2: {1,2,3,5,6} = 5/6; @3: all 6 = 1.
Exposure@2 = [1,2,1,0,1,1] sorted 0,1,1,1,1,2: sum (2j-7)e = -3-1+1+3+10 = 10; n*sum = 36 -> Gini 5/18.
Exposure@3 = [1,3,2,1,1,1] sorted 1,1,1,1,2,3: (-5-3-1+1)+3*2+5*3 = 13; 6*9 = 54 -> 13/54.
ARP@2: u1 .7, u2 .5, u3 .2 -> 7/15.  ARP@3: .6, .4, 1/3 -> 4/9.
APLT@2: 1/2, 1, 1 -> 5/6.  APLT@3: 2/3, 1, 1 -> 8/9.
PopLift@2 = (7/15 - .4)/.4 = 1/6;  @3 = (4/9 - .4)/.4 = 1/9;  input@2 (profile .2) = (7/15 - .2)/.2 = 4/3.
Organic target: only u1 {3} and u2 {2,6,4}; u3 excluded -> n_users 2.
  Recall@3 = (1/1 + 2/3)/2 = 5/6; ARP@3 = (.6+.4)/2 = .5.
Official (|T| = 4,4,3): Recall@3 = (2/3 + 2/3 + 1/3)/3 = 5/9; Recall@2 = 1/2 (unchanged).
"""
import math

import pytest
from pyspark.sql import SparkSession

from fbloop.metrics import evaluate

L = 1 / math.log2(3)
KS = (2, 3)


@pytest.fixture(scope="module")
def spark():
    s = (SparkSession.builder.master("local[1]").appName("test_metrics")
         .config("spark.sql.shuffle.partitions", "2").config("spark.ui.enabled", "false").getOrCreate())
    yield s
    s.stop()


@pytest.fixture(scope="module")
def data(spark):
    items = spark.createDataFrame(
        [(i, i - 1, p, 0, 0, 0, 0, p / 5, i, int(i == 1)) for i, p in zip(range(1, 7), [4, 3, 2, 1, 1, 1])],
        "item_id long, i int, pop long, pop_org long, pop_rec long, n_ev long, n_ev_org long, phi double,"
        " pop_rank int, is_head int")
    users = spark.createDataFrame(
        [(1, 0, 3, 3, .5, .2), (2, 1, 3, 3, .3, .2), (3, 2, 3, 3, .4, .2)],
        "uid long, u int, n_profile int, n_profile_org int, arp_profile double, arp_profile_org double")
    targets = spark.createDataFrame(
        [(1, 1, 3, 0, 0, 1), (1, 3, 1, 1, 1, 0), (2, 2, 1, 1, 1, 0), (2, 6, 1, 1, 1, 0), (2, 4, 2, 2, 1, 0),
         (3, 5, 2, 0, 0, 1), (3, 99, 1, 0, 0, 0)],
        "uid long, item_id long, n_ev long, n_ev_org long, is_org int, in_train int")
    return items, users, targets


def mk_recs(spark, lists):
    return spark.createDataFrame(
        [(u, i, r + 1, 1.0 - r) for u, l in lists.items() for r, i in enumerate(l)],
        "uid long, item_id long, rank int, score double")


@pytest.fixture(scope="module")
def recs(spark):
    return mk_recs(spark, {1: [1, 2, 3], 2: [3, 2, 4], 3: [5, 6, 2]})


def test_toy_all(recs, data):
    items, users, targets = data
    m, pu = evaluate(recs, targets, items, users, target="all", ks=KS)
    a = pytest.approx
    assert m["n_users"] == 3
    assert m["ndcg@2"] == a((2 + L) / (3 * (1 + L)))
    assert m["ndcg@3"] == a((1.5 / (1 + L) + (L + .5) / (1.5 + L) + 1 / (1 + L)) / 3)
    assert m["recall@2"] == a(0.5)
    assert m["recall@3"] == a(13 / 18)
    assert m["coverage@2"] == a(5 / 6) and m["coverage@3"] == a(1.0)
    assert m["gini@2"] == a(5 / 18) and m["gini@3"] == a(13 / 54)
    assert m["arp@2"] == a(7 / 15) and m["arp@3"] == a(4 / 9)
    assert m["aplt@2"] == a(5 / 6) and m["aplt@3"] == a(8 / 9)
    assert m["poplift@2"] == a(1 / 6) and m["poplift@3"] == a(1 / 9)
    assert m["poplift_input@2"] == a(1 / 6)  # default profile_col = arp_profile
    m2, _ = evaluate(recs, targets, items, users, target="all", ks=KS, profile_col="arp_profile_org")
    assert m2["poplift_input@2"] == a(4 / 3)
    rows = {r["uid"]: r for r in pu.collect()}
    assert rows[1]["ndcg@2"] == a(1 / (1 + L)) and rows[2]["recall@3"] == a(2 / 3)
    assert {"uid", "target", "ndcg@2", "recall@3", "arp@2", "aplt@2"} <= set(pu.columns)


def test_oracle(spark, data):
    items, users, targets = data
    oracle = mk_recs(spark, {1: [1, 3, 2], 2: [2, 6, 4], 3: [5, 99, 1]})
    m, _ = evaluate(oracle, targets, items, users, target="all", ks=KS)
    assert m["ndcg@2"] == pytest.approx(1) and m["ndcg@3"] == pytest.approx(1)
    assert m["recall@2"] == pytest.approx(1) and m["recall@3"] == pytest.approx(1)


def test_gini_uniform_and_single(spark, data):
    items, users, targets = data
    uni = mk_recs(spark, {1: [1, 2], 2: [3, 4], 3: [5, 6]})
    m, _ = evaluate(uni, targets, items, users, target="all", ks=(2,))
    assert m["gini@2"] == pytest.approx(0.0)
    single = mk_recs(spark, {1: [1], 2: [1], 3: [1]})
    m, _ = evaluate(single, targets, items, users, target="all", ks=(1,))
    assert m["gini@1"] == pytest.approx(1 - 1 / 6)


def test_official_recall_le_clean(recs, data):
    items, users, targets = data
    c, _ = evaluate(recs, targets, items, users, target="all", ks=KS)
    o, _ = evaluate(recs, targets, items, users, target="all", ks=KS, variant="official")
    assert o["recall@3"] == pytest.approx(5 / 9)
    assert o["recall@2"] == pytest.approx(0.5)
    assert all(o[f"recall@{k}"] <= c[f"recall@{k}"] + 1e-12 for k in KS)


def test_organic_excludes_users(recs, data):
    items, users, targets = data
    m, pu = evaluate(recs, targets, items, users, target="organic", ks=KS)
    assert m["n_users"] == 2 and sorted(r["uid"] for r in pu.collect()) == [1, 2]
    assert m["recall@3"] == pytest.approx(5 / 6)
    assert m["arp@3"] == pytest.approx(0.5)


def test_null_profile_and_user_without_recs(spark, data):
    """B1: user 4 has no organic profile (null), user 5 has a target but no recs."""
    items, users, targets = data
    users2 = spark.createDataFrame(
        [(1, 0, 3, 3, .5, .2), (2, 1, 3, 3, .3, .2), (3, 2, 3, 3, .4, .2), (4, 3, 3, 0, .4, None), (5, 4, 3, 3, .4, .2)],
        "uid long, u int, n_profile int, n_profile_org int, arp_profile double, arp_profile_org double")
    targets2 = targets.unionByName(spark.createDataFrame(
        [(4, 1, 1, 0, 0, 0), (5, 2, 1, 1, 1, 0)],
        "uid long, item_id long, n_ev long, n_ev_org long, is_org int, in_train int"))
    recs2 = mk_recs(spark, {1: [1, 2, 3], 2: [3, 2, 4], 3: [5, 6, 2], 4: [1, 2, 3]})  # user 5: no recs
    a = pytest.approx
    m, pu = evaluate(recs2, targets2, items, users2, target="all", ks=(2,), profile_col="arp_profile_org")
    assert m["n_users"] == 5
    # arp@2 = .7, .5, .2, .7, 0; profile_org mean over users 1,2,3,5 only: numerator (.7+.5+.2+0)/4 = .35
    assert m["poplift_input@2"] == a((.35 - .2) / .2)
    assert m["poplift@2"] == a((.42 - .4) / .4)
    rows = {r["uid"]: r for r in pu.collect()}
    assert rows[5]["ndcg@2"] == 0 and rows[5]["arp@2"] == 0 and rows[5]["recall@2"] == 0
    assert rows[4]["arp_profile"] == a(.4)


def test_novel_and_rec_targets(recs, data):
    items, users, targets = data
    a = pytest.approx
    # rec target: u1 {1}, u3 {5, 99}; u2 has none
    m, _ = evaluate(recs, targets, items, users, target="rec", ks=KS)
    assert m["n_users"] == 2 and m["recall@3"] == a((1 + 1 / 2) / 2)
    # novel (in_train = 0) all: u1 {3}, u2 {2, 6, 4}, u3 {99}
    m, _ = evaluate(recs, targets, items, users, target="all", ks=KS, novel=True)
    assert m["n_users"] == 3
    assert m["ndcg@3"] == a((.5 + (L + .5) / (1.5 + L) + 0) / 3)
    # novel + rec: only u3 {99}, not in the recs
    m, _ = evaluate(recs, targets, items, users, target="rec", ks=KS, novel=True, n_recommendable=4)
    assert m["n_users"] == 1 and m["recall@3"] == 0
    assert m["coverage_recommendable@3"] == a(3 / 4)  # recs of the evaluated user: 5, 6, 2
