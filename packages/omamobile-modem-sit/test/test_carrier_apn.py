# SPDX-License-Identifier: MIT
"""The automatic APN: the SIM's home network code looked up in the project's
overrides, then in the carrier database. Every IMSI here is a made-up one:
a carrier's public network code followed by zeros."""
import env  # noqa: F401  (paths and sys.path first)
import os
from pathlib import Path
import tempfile
import unittest

import carrier_apn

HERE = Path(__file__).resolve().parent
OVERRIDES = HERE.parent / 'share' / 'apn-overrides.conf'
SYSTEM_DB = Path('/usr/share/mobile-broadband-provider-info/serviceproviders.xml')

# Shaped like serviceproviders.xml (serviceproviders.2.dtd), with the cases
# that matter: an operator and resellers sharing a code, primary="true",
# an IMS APN filed as internet, MMS-only APNs and a two-digit-MNC country.
FAKE_DB = '''<?xml version="1.0"?>
<serviceproviders format="2.0">
<country code="us">
  <provider><name>Example Reseller</name><gsm>
    <network-id mcc="310" mnc="410"/>
    <apn value="reseller.example"><usage type="internet"/></apn></gsm></provider>
  <provider><name>Example Operator</name><gsm>
    <network-id mcc="310" mnc="150"/><network-id mcc="310" mnc="410"/>
    <apn value="operator.example"><usage type="mms-internet-hipri"/></apn>
    <apn value="attach.example"><usage type="ia"/></apn></gsm></provider>
  <provider><name>Example IMS First</name><gsm>
    <network-id mcc="311" mnc="480"/>
    <apn value="ims"><usage type="internet"/></apn>
    <apn value="first.example"><usage type="internet"/></apn></gsm></provider>
  <provider primary="false"><name>Example MVNO</name><gsm>
    <network-id mcc="310" mnc="260"/>
    <apn value="mvno.example"><usage type="internet"/></apn></gsm></provider>
  <provider primary="true"><name>Example Wholesale</name><gsm>
    <network-id mcc="310" mnc="260"/>
    <apn value="mms.example"><usage type="mms"/></apn>
    <apn value="wholesale.example"><usage type="internet"/></apn></gsm></provider>
</country>
<country code="gb">
  <provider><name>Example UK</name><gsm>
    <network-id mcc="234" mnc="15"/>
    <apn value="uk.example"/></gsm></provider>
</country>
</serviceproviders>
'''


def imsi(mcc, mnc):
    return mcc + mnc + '0' * (15 - len(mcc) - len(mnc))


class CarrierApnTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='carrier-apn-')
        self.db = os.path.join(self.dir, 'serviceproviders.xml')
        Path(self.db).write_text(FAKE_DB)
        self.none = os.path.join(self.dir, 'absent.conf')

    def tearDown(self):
        for name in os.listdir(self.dir):
            os.unlink(os.path.join(self.dir, name))
        os.rmdir(self.dir)

    def look(self, mcc, mnc, overrides=None):
        return carrier_apn.lookup(imsi(mcc, mnc), self.db, overrides or self.none)

    def test_home_plmn_keeps_only_the_network_code(self):
        self.assertEqual(carrier_apn.home_plmn(imsi('311', '480')), ('311', ['480', '48']))
        self.assertEqual(carrier_apn.home_plmn(imsi('234', '15')), ('234', ['15', '150']))
        for bad in ('', '31148', '3114800000000000', '31148x000000000', None):
            with self.assertRaises(ValueError):
                carrier_apn.home_plmn(bad)

    def test_the_operator_wins_over_a_reseller_on_its_code(self):
        found = self.look('310', '410')
        self.assertEqual((found['apn'], found['attach_apn'], found['source']),
                         ('operator.example', 'attach.example', 'carrier-database'))
        # No "ia" APN: attach with the internet APN ('').
        self.assertEqual(self.look('310', '260')['attach_apn'], '')

    def test_primary_true_and_internet_usage(self):
        self.assertEqual(self.look('310', '260')['apn'], 'wholesale.example')

    def test_an_ims_apn_is_never_the_internet_apn(self):
        self.assertEqual(self.look('311', '480')['apn'], 'first.example')

    def test_two_digit_mnc_and_an_apn_without_usage(self):
        self.assertEqual(self.look('234', '15')['apn'], 'uk.example')

    def test_unknown_code_and_missing_database(self):
        self.assertIsNone(self.look('001', '01'))
        self.assertIsNone(carrier_apn.lookup(imsi('310', '410'), os.path.join(self.dir, 'none.xml'), self.none))
        Path(self.db).write_text('<not xml')
        self.assertIsNone(self.look('310', '410'))

    def test_overrides_come_first_and_are_checked(self):
        path = os.path.join(self.dir, 'overrides.conf')
        Path(path).write_text('[311/480]\nname = Example\napn = override.example\nims_apn = ims.example\n'
                              '[310/410]\napn = bad apn\n')
        found = self.look('311', '480', path)
        self.assertEqual((found['apn'], found['ims_apn'], found['source']),
                         ('override.example', 'ims.example', 'override'))
        # A value that isn't a plain APN is ignored: the database answers.
        self.assertEqual(self.look('310', '410', path)['apn'], 'operator.example')

    def test_no_part_of_the_imsi_is_returned(self):
        subscriber = '311480' + '987654321'
        found = carrier_apn.lookup(subscriber, self.db, self.none)
        self.assertNotIn('987654321', repr(found))

    def test_shipped_overrides_give_verizon_codes_stocks_setup(self):
        """What registered IMS and carried calls and texts on the 7 Pro on
        2026-11-03: no attach APN, IMS first on CID 2, the internet on CID 3,
        stock's four profiles. Every Verizon code, the "like" ones included."""
        codes = [('310', m) for m in ('010', '011', '012')] + [('311', '48' + d) for d in '0123456789']
        for mcc, mnc in codes:
            with self.subTest(mcc=mcc, mnc=mnc):
                found = carrier_apn.lookup(imsi(mcc, mnc), self.db, str(OVERRIDES))
                self.assertEqual((found['apn'], found['attach_apn'], found['ims_apn'], found['ims_first'],
                                  found['internet_cid'], found['carrier'], found['source']),
                                 ('VZWINTERNET', 'none', 'IMS', True, 3, 'Verizon', 'override'))
                self.assertEqual(found['profiles'], [
                    ('0', 'VZWINTERNET; types=default,supl,dun; ip=ipv4v6'),
                    ('2', 'IMS; types=ia,ims; ip=ipv4v6; roaming_ip=ipv6'),
                    ('3', 'VZWADMIN; types=fota'),
                    ('4', 'VZWAPP; types=cbs,mms')])
        text = OVERRIDES.read_text()
        self.assertIn('https://www.verizon.com/support/', text)
        self.assertNotIn('attach_apn = vzwims', text)

    def test_shipped_overrides_give_vodafone_italy_its_own_apn(self):
        """222/10 is shared in the database by Vodafone and two resellers,
        none primary; the reseller listing two codes would win the rank.
        The override gives Vodafone's own APN; a CoopVoce SIM (222/53)
        still gets CoopVoce's from the database."""
        path = os.path.join(self.dir, 'it.xml')
        Path(path).write_text('''<?xml version="1.0"?>
<serviceproviders format="2.0"><country code="it">
  <provider><name>Vodafone</name><gsm><network-id mcc="222" mnc="10"/>
    <apn value="mobile.vodafone.it"><usage type="internet"/></apn></gsm></provider>
  <provider><name>WEB CoopVoce</name><gsm>
    <network-id mcc="222" mnc="10"/><network-id mcc="222" mnc="53"/>
    <apn value="internet.coopvoce.it"><usage type="internet"/></apn></gsm></provider>
</country></serviceproviders>
''')
        self.assertEqual(carrier_apn.lookup(imsi('222', '10'), path, self.none)['apn'], 'internet.coopvoce.it')
        found = carrier_apn.lookup(imsi('222', '10'), path, str(OVERRIDES))
        self.assertEqual((found['apn'], found['attach_apn'], found['carrier'], found['source']),
                         ('mobile.vodafone.it', '', 'Vodafone', 'override'))
        found = carrier_apn.lookup(imsi('222', '53'), path, str(OVERRIDES))
        self.assertEqual((found['apn'], found['source']), ('internet.coopvoce.it', 'carrier-database'))
        self.assertIn('https://www.vodafone.it/', OVERRIDES.read_text())

    def test_override_keys_are_checked_and_like_is_one_hop(self):
        path = os.path.join(self.dir, 'overrides.conf')
        Path(path).write_text(
            '[311/480]\nname = A\napn = a.example\nattach_apn = none\nims_first = maybe\ninternet_cid = 2\n'
            'profile_2 = ims.example; types=ims\nprofile_x = junk\n'
            '[310/410]\nlike = 311/480\napn = b.example\nims_first = yes\ninternet_cid = 16\n'
            '[310/260]\nlike = 310/410\n'
            '[310/150]\nlike = 999/99\n')
        a = self.look('311', '480', path)
        # internet_cid 2 is the IMS bearer's: refused by the override itself,
        # named as the override's, so start() never blames [network] for it.
        self.assertEqual((a['apn'], a['attach_apn'], a['ims_first'], a['internet_cid'], a['profiles']),
                         ('a.example', 'none', None, None, [('2', 'ims.example; types=ims')]))
        self.assertEqual(a['refused'], ['ims_first', 'internet_cid (1..15, not 2: the IMS bearer)'])
        b = self.look('310', '410', path)
        # The section's own keys win over the liked section's; a bad value is left out.
        self.assertEqual((b['apn'], b['attach_apn'], b['ims_first'], b['internet_cid'], b['carrier']),
                         ('b.example', 'none', True, None, 'A'))
        self.assertEqual(b['refused'], ['internet_cid (1..15, not 2: the IMS bearer)'])
        # c likes b, whose internet_cid = 16 it inherits, refused there too.
        self.assertEqual(self.look('310', '260', path)['refused'], ['internet_cid (1..15, not 2: the IMS bearer)'])
        # One hop only: a section liking a "like" section gets that section's
        # own keys (its apn), not its target's (the attach APN).
        c = self.look('310', '260', path)
        self.assertEqual((c['apn'], c['attach_apn'], c['ims_first']), ('b.example', '', True))
        # A dangling "like" falls through to the section's own keys (none: the database).
        self.assertEqual(self.look('310', '150', path)['source'], 'carrier-database')

    def test_database_entries_carry_no_bearer_order(self):
        found = self.look('310', '410')
        self.assertEqual((found['ims_first'], found['internet_cid'], found['profiles']), (None, None, []))

    def test_mvno_longest_imsi_prefix_wins_and_invalid_prefix_ignored(self):
        path = os.path.join(self.dir, 'mvno.conf')
        Path(path).write_text(
            '[310/260]\nname = Host\napn = host.example\n'
            '[310/260:imsi=3102609]\nname = BroadMVNO\napn = broad.example\nims_first = yes\n'
            '[310/260:imsi=31026097]\nlike = 310/260:imsi=3102609\napn = exact.example\n'
            '[310/260:imsi=bad]\nname = Bad1\napn = bad1.example\n'
            '[310/260:imsi=31041097]\nname = BadPLMN\napn = badplmn.example\n'
            '[310/260:imsi=310260]\nname = TooShort\napn = short.example\n')
        subscriber = '310260970123456'
        mvno = carrier_apn.lookup(subscriber, self.db, path)
        self.assertEqual((mvno['apn'], mvno['ims_first'], mvno['carrier'], mvno['source']),
                         ('exact.example', True, 'BroadMVNO', 'override'))
        self.assertNotIn('0123456', repr(mvno))
        self.assertNotIn('31026097', repr(mvno))
        host = carrier_apn.lookup('310260000123456', self.db, path)
        self.assertEqual((host['apn'], host['carrier'], host['source']), ('host.example', 'Host', 'override'))
        bad = os.path.join(self.dir, 'mvno-bad-only.conf')
        Path(bad).write_text('[310/260:imsi=notdigits]\napn = bad.example\n')
        self.assertEqual(carrier_apn.lookup(subscriber, self.db, bad)['source'], 'carrier-database')

    def test_shipped_overrides_match_google_fi_without_hijacking_tmobile(self):
        import data_call
        fi = carrier_apn.lookup('310260970123456', self.db, str(OVERRIDES))
        self.assertEqual((fi['apn'], fi['attach_apn'], fi['ims_apn'], fi['carrier'], fi['source']),
                         ('h2g2', 'h2g2', 'ims', 'Google Fi', 'override'))
        self.assertEqual(fi['profiles'], [
            ('0', 'h2g2; types=default,supl,mms,fota,cbs,ia; ip=ipv6; roaming_ip=ipv4'),
            ('1', 'h2g2-T; types=dun; ip=ipv6; roaming_ip=ipv4'),
            ('2', 'ims; types=ims; ip=ipv6; roaming_ip=ipv4v6')])
        self.assertEqual(fi['refused'], [])
        for key, value in fi['profiles']:
            parsed = data_call.parse_profile(key, value)
            self.assertTrue(parsed.apn)
        tmo = carrier_apn.lookup('310260000123456', self.db, str(OVERRIDES))
        self.assertEqual((tmo['apn'], tmo['source']), ('wholesale.example', 'carrier-database'))


@unittest.skipUnless(SYSTEM_DB.exists(), 'mobile-broadband-provider-info is not installed')
class SystemDatabaseTests(unittest.TestCase):
    """The installed database with the shipped overrides: the big three US
    carriers and a reseller SIM on Verizon's network."""
    def look(self, mcc, mnc):
        return carrier_apn.lookup(imsi(mcc, mnc), str(SYSTEM_DB), str(OVERRIDES))

    def test_verizon_and_its_resellers(self):
        self.assertEqual(self.look('311', '480')['apn'], 'VZWINTERNET')

    def test_t_mobile(self):
        self.assertEqual(self.look('310', '260')['apn'], 'fast.t-mobile.com')

    def test_google_fi(self):
        self.assertEqual(carrier_apn.lookup('310260970000000', str(SYSTEM_DB), str(OVERRIDES))['apn'], 'h2g2')

    def test_vodafone_italy_not_a_reseller(self):
        found = self.look('222', '10')
        self.assertEqual((found['apn'], found['carrier']), ('mobile.vodafone.it', 'Vodafone'))

    def test_att_operator_not_a_reseller(self):
        found = self.look('310', '410')
        self.assertEqual(found['carrier'], 'AT&T')
        self.assertTrue(found['apn'])


if __name__ == '__main__':
    unittest.main()
