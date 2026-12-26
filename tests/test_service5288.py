import unittest
from unittest.mock import patch

from recover5288 import check_directory, supplement
from service5288 import LISTING_MODULES, recovered_listing
from storage import Sector, decode, labels


class ServiceRecoveryTest(unittest.TestCase):
    def test_overlay_directory(self):
        data = bytearray(384*128)
        keys = '60 62 64 65 70 72 73 81 82'.split()
        for i in range(64):
            at = i//8*128+i%8*10
            name,first,last = (keys[i],9+8*i,14+8*i) if i<9 else ('  ',385,378)
            data[at:at+6] = name.encode('cp037')+first.to_bytes(2,'big')+last.to_bytes(2,'big')
        self.assertEqual(len(check_directory(data)),9)
        with self.assertRaises(ValueError):
            check_directory(data[:-1])
        data[13] = 9
        with self.assertRaises(ValueError):
            check_directory(data)

    def test_supplement_record_lengths_and_padding(self):
        data = bytes(range(256))*5
        sectors = decode(supplement({'EXAMPLE':(0,data,128)}))
        labs = [s for _,_,_,s in labels(sectors) if s.startswith('HDR1')]
        self.assertEqual(int(labs[0][53:57]),128)
        self.assertEqual(int(labs[0][57:62]),768)
        payload = b''.join(s.data for s in sectors if s.track)
        self.assertEqual(payload[:2048],data+bytes(768))
        self.assertEqual(len(sectors),1268)

    def test_exact_lengths_and_ambiguous_or_damaged_source(self):
        area = bytearray(1216*1024)
        objects = {}
        start = 1024
        for name, pages in LISTING_MODULES.items():
            header = name.ljust(8).encode('cp037') + bytes(12) + bytes([0,pages,1,21])
            obj = header.ljust(pages*256,b'X')
            objects[name] = obj
            area[start:start+len(obj)] = obj
            start += (pages+3)//4*1024
        sectors = []
        for k in range(1216):
            t,h,r = k//16+1,k//8%2,k%8+1
            data = bytes(area[k*1024:(k+1)*1024])
            sectors.append(Sector(t,h,t,h,r,3,1024,1,data))
        with patch('service5288.decode',return_value=sectors):
            self.assertEqual(recovered_listing(b''),objects)
            sectors[-1] = sectors[-1]._replace(data=sectors[1].data)
            with self.assertRaisesRegex(ValueError,'ambiguous'):
                recovered_listing(b'')
            sectors[1] = sectors[1]._replace(kind=0,data=None)
            with self.assertRaisesRegex(ValueError,'medium'):
                recovered_listing(b'')
