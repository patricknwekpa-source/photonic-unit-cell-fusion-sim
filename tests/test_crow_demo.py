import unittest
import numpy as np
from tools.render_crow_demo import configuration, populations, frame

class CrowDemoTests(unittest.TestCase):
    def test_initial_and_conservation(self):
        p=populations(8,np.linspace(0,15,61))
        np.testing.assert_allclose(p[0],[1,0,0,0,0,0,0,0],atol=1e-12)
        np.testing.assert_allclose(p.sum(axis=1),1,atol=1e-12)
        self.assertTrue(np.all(p>=0))

    def test_two_site_analytic(self):
        t=np.linspace(0,3,12)
        np.testing.assert_allclose(populations(2,t),np.stack([np.cos(t)**2,np.sin(t)**2],axis=1),atol=1e-12)

    def test_detuning_changes_dynamics(self):
        t=np.linspace(0,12,61)
        p=populations(8,t,detuned=4,delta=3)
        np.testing.assert_allclose(p.sum(axis=1),1,atol=1e-12)
        self.assertGreater(np.max(np.abs(p-populations(8,t))),0.1)

    def test_config_and_frames(self):
        a,s=configuration()
        for t in (0,9,18,26):
            self.assertEqual(frame(t,a,s).size,(960,540))

if __name__=="__main__":
    unittest.main()
