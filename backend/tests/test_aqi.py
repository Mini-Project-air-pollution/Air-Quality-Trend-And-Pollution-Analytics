"""Run: python -m unittest discover tests   (no database needed)"""
import unittest
import aqi


class AqiTests(unittest.TestCase):
    def test_worked_example(self):
        self.assertEqual(aqi.sub_index('PM2.5', 45)['index'], 75)

    def test_band_edges(self):
        for value, expected in [(0, 0), (30, 50), (31, 51), (60, 100), (61, 101), (250, 400)]:
            self.assertEqual(aqi.sub_index('PM2.5', value)['index'], expected)
        self.assertEqual(aqi.sub_index('CO', 2.0)['index'], 100)

    def test_aqi_is_the_largest(self):
        result = aqi.calculate({'PM2.5': 45, 'PM10': 80, 'NO2': 20})
        self.assertEqual((result['aqi'], result['category'], result['main']), (80, 'Satisfactory', 'PM10'))

    def test_needs_three_and_a_particle_value(self):
        for bad in ({'PM2.5': 1, 'PM10': 2}, {'NO2': 1, 'SO2': 2, 'CO': 1}):
            with self.assertRaises(ValueError):
                aqi.calculate(bad)

    def test_cap_at_500(self):
        result = aqi.sub_index('PM10', 999)
        self.assertEqual(result['index'], 500)
        self.assertTrue(result['capped'])
        self.assertTrue(result['above_breakpoint'])

    def test_extended_sub_index_fields(self):
        result = aqi.sub_index('PM2.5', 45)
        self.assertAlmostEqual(result['raw_index'], 74.66, places=2)
        self.assertEqual(result['b_low'], 31)
        self.assertEqual(result['b_high'], 60)
        self.assertEqual(result['i_low'], 51)
        self.assertEqual(result['i_high'], 100)
        self.assertEqual(result['period'], '24-hour avg')
        self.assertFalse(result['capped'])

    def test_metadata_helpers(self):
        details = aqi.field_details()
        self.assertEqual(len(details), 6)
        self.assertEqual(details[0]['name'], 'PM2.5')
        self.assertEqual(details[0]['range_label'], '0 – 380 µg/m³')
        self.assertEqual(len(details[0]['bands']), 6)

        rows = aqi.breakpoint_rows()
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0]['category'], 'Good')
        self.assertEqual(rows[-1]['ranges']['SO2'], {'b_low': 1601, 'b_high': 2400})


if __name__ == '__main__':
    unittest.main()
