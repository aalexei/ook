#!/usr/bin/env python3
import unittest, sys, os

tests = [
    ['ISBN 978-1-64327-760-8 (mobi)\n     DOI 10.1088/2053-2571/ab3a99 Version: 20191101','10.1088/2053-2571/ab3a99'],
    ['DOI 10.1088/2053-2571/ab3c46','10.1088/2053-2571/ab3c46'],
    ['DOI:10.1145/3241036','10.1145/3241036'],
    ['https://doi.org/10.1038/s41586-019-1287-z','10.1038/s41586-019-1287-z'],
    ['https://doi.org/10.1088/1742-5468/abd30f','10.1088/1742-5468/abd30f'],
    ['Digital Object Identifier (DOI) 10.1007/s00220-012-1423-1','10.1007/s00220-012-1423-1'],
    ['https://doi.org/10.1007/s11128-020-02930-z','10.1007/s11128-020-02930-z'],
    ['http://dx.doi.org/10.1016/j.aop.2015.01.031', '10.1016/j.aop.2015.01.031'],
    ['https://doi.org/10.1088/1367-2630/aa68ef','10.1088/1367-2630/aa68ef'],
    ['http://dx.doi.org/10.1016/j.physleta.2015.08.008','10.1016/j.physleta.2015.08.008'],
    ['http://dx.doi.org/10.1098/rspa.2014.0633','10.1098/rspa.2014.0633'],
    ['http://dx.doi.org/10.1016/j.physrep.2014.03.001','10.1016/j.physrep.2014.03.001'],
    ['C 2014 AIP Publishing LLC. [http://dx.doi.org/10.1063/1.4892761]','10.1063/1.4892761'],
    ['http://dx.doi.org/10.1364/OPTICA.3.000876','10.1364/optica.3.000876'],
    ['http://dx.doi.org/10.1016/j.physrep.2013.11.002','10.1016/j.physrep.2013.11.002'],
    ['http://dx.doi.org/10.1016/j.physleta.2015.08.008','10.1016/j.physleta.2015.08.008'],
    ['http://dx.doi.org/10.1016/j.aop.2014.09.008','10.1016/j.aop.2014.09.008'],
    ['http://dx.doi.org/10.1364/XX.99.099999','10.1364/xx.99.099999'],
    ['http://dx.doi.org/10.1364/OL.41.005563','10.1364/ol.41.005563'],
    ['dx.doi.org/10.1021/nl200782v | Nano Lett. 2011, 11, 2137–2141','10.1021/nl200782v'],
    ['View online: https://doi.org/10.1119/1.18197','10.1119/1.18197'],
    ['Article available at http://www.europhysicsnews.org or http://dx.doi.org/10.1051/epn:2005205','10.1051/epn:2005205'],
    ['DOI: 10.1103/PhysRevLett.125.110401', '10.1103/physrevlett.125.110401'],
    ['https://doi.org/10.1088/1367-2630/aad9b9','10.1088/1367-2630/aad9b9'],
    ['DOI 10.1007/978-3-642-30293-0','10.1007/978-3-642-30293-0'],
    ['58:2, 67-196, DOI: 10.1080/00018730902831009','10.1080/00018730902831009'],
    ['doi:10.1016/S0375-9601(03)01051-X','10.1016/s0375-9601(03)01051-x'],
    ['Quanta | DOI: 10.12743/quanta.v3i1.22','10.12743/quanta.v3i1.22'],
    ['150404 (2012)), and DOI (10.1103/PhysRevLett.109.150404).','10.1103/physrevlett.109.150404'],
    ['Quanta | DOI: 10.12743/quanta.v3i1.22 ','10.12743/quanta.v3i1.22'],
    ['This article’s doi:\n10.1146/annurev-conmatphys-062910-140506','10.1146/annurev-conmatphys-062910-140506'],
]

# eek plugin folders aren't importable packages, so load the module by path
import importlib.util
from pathlib import Path
import ook.eeks

_path = Path(ook.eeks.__file__).parent/"FileInspection"/"extract_doi.py"
_spec = importlib.util.spec_from_file_location("extract_doi", _path)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
extractDOI = _mod.extractDOI

class TestDoiParsing(unittest.TestCase):

    def test_doistrings(self):
        for s,t in tests:
            with self.subTest(t):
                data = extractDOI(s)
                self.assertEqual(data['doi'],t)

if __name__ == '__main__':
    unittest.main()
