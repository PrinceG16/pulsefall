import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('refresh', Path(__file__).resolve().parents[1] / 'refresh.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)

def page(count=100, malformed=None):
    rows=[]
    for i in range(count):
        cells = '<td>broken</td>' if i == malformed else f'<td><div>Artist {i} - Title &amp; {i}</div></td><td>{1000-i:,}</td><td>0</td>'
        rows.append('<tr>' + cells + '</tr>')
    return ('<table class="addpos sortable"><tbody>' + ''.join(rows) + '</tbody></table>').encode()

class RefreshTests(unittest.TestCase):
    def test_100_ranked_entries_and_entities(self):
        data=refresh.parse(page(101), 'test')
        self.assertEqual(len(data['entries']), 100)
        self.assertEqual(data['entries'][0]['title'], 'Title & 0')
        self.assertEqual(data['entries'][-1]['rank'], 100)
        self.assertTrue(all(row['status'] == 'unavailable' for row in data['entries']))
    def test_incomplete_or_malformed_input_is_rejected(self):
        with self.assertRaises(ValueError): refresh.parse(page(99), 'test')
        with self.assertRaises(ValueError): refresh.parse(page(100, 30), 'test')
    def test_wrong_order_is_rejected(self):
        data=page().replace(b'999</td>',b'1,999</td>')
        with self.assertRaises(ValueError): refresh.parse(data, 'test')

if __name__ == '__main__': unittest.main()
