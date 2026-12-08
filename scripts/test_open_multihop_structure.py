import unittest

from audit_open_multihop_structure import describe, equivalent


class StructureTests(unittest.TestCase):
    def test_direct_shortest_path_even_if_a_longer_proof_exists(self):
        facts=[("A","B"),("B","C"),("A","C")]
        self.assertEqual(describe(facts,"A","C")["forward"],1)
        self.assertEqual(describe(facts,"C","A")["reverse"],1)
        self.assertEqual(describe(facts,"C","A")["gold"],"否")

    def test_unknown_types_and_single_edge_intervention(self):
        positive=[("A","B"),("B","C"),("D","E")]
        flipped=[("A","B"),("C","B"),("D","E")]
        self.assertEqual(describe(positive,"A","C")["structure"],"provable-2")
        for facts,query,expected,und,n in ((flipped,("A","C"),"connected-incomparable",2,2),
                (positive,("A","E"),"separate-components",None,2),
                (positive,("A","F"),"missing-right",None,1)):
            d=describe(facts,*query)
            self.assertEqual([d["gold"],d["structure"],d["undirected"],d["presence"]],["无法确定",expected,und,n])

    def test_two_hop_rewire_holds_every_degree_constant(self):
        left=[("A","B"),("B","C"),("D","E"),("E","F")]
        cross=[("A","B"),("B","F"),("D","E"),("E","C")]
        for q,gold in (("AC","是"),("CA","否")):
            a,b=describe(left,*q),describe(cross,*q)
            self.assertEqual([a["gold"],b["gold"]],[gold,"无法确定"])
            self.assertEqual(a["endpoint_degrees"],b["endpoint_degrees"])
            self.assertEqual(a["role_guess"],b["role_guess"])
        for n in "ABCDEF":
            for i in range(2):
                self.assertEqual(sum(e[i]==n for e in left),sum(e[i]==n for e in cross))

    def test_rename_requires_disjoint_bijective_named_roles(self):
        def row(a,b,c):return {"edges":[(a,b),(b,c)],"names":[a,b,c],"query":[a,c]}
        self.assertTrue(equivalent(row("甲","乙","丙"),row("丁","戊","己")))
        self.assertFalse(equivalent(row("甲","乙","丙"),row("丁","戊","戊")))
        self.assertFalse(equivalent(row("甲","乙","丙"),row("丁","乙","己")))


if __name__=="__main__":unittest.main()
