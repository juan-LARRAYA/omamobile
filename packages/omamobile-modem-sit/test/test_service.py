# SPDX-License-Identifier: MIT
import env  # noqa: F401  (paths and sys.path first)
import json
import os
from pathlib import Path
import struct
import socket
import tempfile
import unittest
from unittest.mock import Mock, MagicMock, patch
import paths
import service as app_service

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name)
        self.paths=patch.object(paths,'RUN',self.root); self.paths.start()
        self.db=app_service.database(self.root/'db')
        self.client=Mock(); self.client.next_indication.return_value=None
        self.service=app_service.Service(self.client,self.db)
        self.service.ready=Mock()
    def tearDown(self):
        self.db.close(); self.paths.stop(); self.temp.cleanup()
    def test_phone_reset_indication_logs_its_first_bytes_raw(self):
        packet = struct.pack('<BBHHH', 2, 0, 0x0804, 8 + 6, 0) + bytes([0x08, 0x02, 0x00, 0x00, 0xaa, 0xbb])
        with patch('builtins.print') as out:
            self.service.event(packet)
        line = ' '.join(str(a) for a in out.call_args.args)
        self.assertEqual(line, 'Modem reset indication (IND_PHONE_RESET, 6 payload bytes): '
                         'bytes 0x08..0x0b = 08 02 00 00 (reset type and cause somewhere here, '
                         'offsets unconfirmed); not acted on')
        self.assertNotIn('aa', line)                     # only the first four bytes
        self.client.request.assert_not_called()          # logged, never answered
        self.assertEqual(self.service.indication_counts['0804'], 1)
    def test_network_time_zone_is_kept_and_published(self):
        # A test network (PLMN 00101): 2030-06-15 12:34:56 UTC, UTC+5:45 (23 quarter hours), no DST.
        payload = bytes([1, 30, 6, 15, 12, 34, 56, 23, 0, 4, 1]) + b'00101' + bytes(9)
        packet = struct.pack('<BBHHH', 2, 0, 0x0905, 8 + len(payload), 0) + payload
        self.service.publish = Mock()
        with patch('builtins.print') as out:
            self.service.event(packet)
        self.assertEqual(self.service.network_time['utc'], '2030-06-15T12:34:56Z')
        self.assertEqual(self.service.network_time['offset_minutes'], 345)
        self.assertEqual(self.service.network_time['dst'], 0)
        self.assertEqual(self.service.network_time['plmn'], '00101')
        self.assertIn('UTC+345 min', ' '.join(str(a) for a in out.call_args.args))
        self.service.publish.assert_called_once()
        self.client.request.assert_not_called()
    def test_network_time_west_of_utc_and_short(self):
        nitz = app_service.network_time(bytes([1, 30, 1, 2, 3, 4, 5, 0xd8, 0]))   # -40 quarter hours
        self.assertEqual(nitz['offset_minutes'], -600)
        self.assertEqual(nitz['plmn'], '')
        self.assertIsNone(app_service.network_time(bytes(8)))
    def test_short_phone_reset_indication(self):
        self.assertIn('bytes 0x08..0x09 = 01 07',
                      app_service.reset_indication(struct.pack('<BBHHH', 2, 0, 0x0804, 10, 0) + b'\x01\x07'))
        self.assertIn('no payload', app_service.reset_indication(struct.pack('<BBHHH', 2, 0, 0x0804, 8, 0)))
    def test_send_idempotency_after_success_and_unknown_response(self):
        for i,reply in enumerate((bytes(253),TimeoutError())):
            self.client.request.side_effect=[bytes([1])+bytes(12),reply]
            req=dict(request_id=str(i)*32,number='+12025550123',text='Hello €')
            result=self.service.send_sms(req)
            self.assertEqual(result['state'],'sent' if i==0 else 'unknown')
            before=self.client.request.call_count
            repeated=self.service.send_sms(req)
            self.assertEqual(repeated['state'],result['state'])
            self.assertEqual(self.client.request.call_count,before)
    def deliver_sms(self, text, second=0, reference=1, part=None, month=9):
        """One SMS indication with the service centre's time 2026-<month>-29 12:34:<second>."""
        head=bytes([5,0,3,*part]) if part else b''
        body=head+text.encode('utf-16-be')
        swap=lambda n: n%10<<4|n//10
        data=(bytes.fromhex('07912120550521f3')+bytes([0x40 if part else 0])+bytes.fromhex('0b912120550521f30008')
              +bytes([0x62,swap(month),0x92,0x21,0x43,swap(second),0,len(body)])+body)
        with patch.object(paths,'INBOX',self.root/'inbox'):
            self.service.event(struct.pack('<BBHHHBB',2,0,0x0d1e,10+len(data),0,reference,len(data))+data)
    def shown_texts(self):
        return [m['text'] for m in self.service.dispatch(dict(action='sms-list'))]
    def test_an_sms_delivered_again_is_acknowledged_but_shown_once(self):
        self.deliver_sms('hello',reference=1)
        self.deliver_sms('hello',reference=2)
        self.assertEqual(self.shown_texts(),['hello'])
        self.assertEqual([c.args for c in self.client.request.call_args_list],
                         [(0x0d1d,struct.pack('<IBI',1,r,0)) for r in (1,2)])
        self.service.dispatch(dict(action='sms-delete',id=self.service.dispatch(dict(action='sms-list'))[0]['id']))
        self.deliver_sms('hello',reference=3)
        self.assertEqual(self.shown_texts(),[])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM imported').fetchone()[0],3)
    def test_the_same_text_sent_twice_is_shown_twice(self):
        self.deliver_sms('hello',second=1)
        self.deliver_sms('hello',second=2)
        self.deliver_sms('other',second=2)
        self.assertEqual(self.shown_texts(),['hello','hello','other'])
    def test_an_sms_without_a_readable_time_is_never_taken_for_a_repeat(self):
        for _ in range(2): self.deliver_sms('hello',month=13)
        self.assertEqual(self.shown_texts(),['hello','hello'])
    def test_a_part_delivered_again_does_not_join_a_later_sms(self):
        self.deliver_sms('one ',1,part=(7,2,1)); self.deliver_sms('two',2,part=(7,2,2))
        self.deliver_sms('two',2,part=(7,2,2))
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM parts').fetchone()[0],0)
        # the sender's reference number comes round again
        self.deliver_sms('three ',8,part=(7,2,1)); self.deliver_sms('four',9,part=(7,2,2))
        self.assertEqual(self.shown_texts(),['one two','three four'])
    def test_a_part_delivered_again_days_later_still_completes_its_sms(self):
        with patch.object(app_service.time,'time',return_value=1e9) as now:
            self.deliver_sms('one ',1,part=(7,2,1))
            now.return_value+=2*86400
            self.deliver_sms('two',2,part=(7,2,2)); self.deliver_sms('one ',1,part=(7,2,1))
        self.assertEqual(self.shown_texts(),['one two'])
    def test_shown_sms_are_remembered_after_an_upgrade_and_up_to_a_limit(self):
        self.db.execute('DROP TABLE shown'); self.db.commit()     # a database from before 0.3.66
        app_service.database(self.root/'db').close()
        with patch.object(app_service,'SHOWN_LIMIT',2):
            for second in range(4): self.deliver_sms('hello',second)
            self.assertEqual(self.db.execute('SELECT COUNT(*) FROM shown').fetchone()[0],2)
            for second in (2,3): self.deliver_sms('hello',second)
        self.assertEqual(self.shown_texts(),['hello']*4)
    def test_wap_push_parts_join_into_data(self):
        inbox=self.root/'inbox'; inbox.mkdir()
        pieces=[bytes(range(0,100)),bytes(range(100,160))]
        for seq,piece in enumerate(pieces,1):
            ud=bytes.fromhex('0b05040b8423f000030902')+bytes([seq])+piece
            tpdu=bytes.fromhex('440b912120550521f3000462909221436500')+bytes([len(ud)])+ud
            data=bytes.fromhex('07912120550521f3')+tpdu
            path=inbox/f'{seq}.sit'
            path.write_bytes(bytes(2)+struct.pack('<H',0x0d1e)+bytes(5)+bytes([len(data)])+data)
            self.service.ingest(path)
        listed=self.service.dispatch(dict(action='sms-list'))
        self.assertEqual(len(listed),1)
        self.assertEqual((listed[0]['number'],listed[0]['text'],listed[0]['data']),('+12025550123','',b''.join(pieces).hex()))
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM parts').fetchone()[0],0)
    def incoming_sms(self, reference, cut=0):
        # each message has its own second, as the sender's next one would
        data=bytes.fromhex(f'07912120550521f3000b912120550521f300006290922143{reference}00005e8329bfd06')
        return struct.pack('<BBHHHBB',2,0,0x0d1e,10+len(data),0,reference,len(data))+data[:len(data)-cut]
    def test_a_failed_sms_acknowledgement_keeps_the_text_and_the_service(self):
        with patch.object(paths,'INBOX',self.root/'inbox'):
            for i,(error,said) in enumerate(((app_service.ModemError(2,b''),'modem error 2'),(TimeoutError('SIT'),'no reply')),1):
                self.client.request.side_effect=error
                with patch('builtins.print') as out: self.service.event(self.incoming_sms(i))
                self.assertEqual(self.client.request.call_args.args,(0x0d1d,struct.pack('<IBI',1,i,0)))
                self.assertTrue(any(said in ' '.join(map(str,c.args)) for c in out.call_args_list))
                listed=self.service.dispatch(dict(action='sms-list'))
                self.assertEqual([m['text'] for m in listed],['hello']*i)
    def test_a_lost_modem_channel_during_the_acknowledgement_is_still_fatal(self):
        with patch.object(paths,'INBOX',self.root/'inbox'):
            for error in (RuntimeError('invalid SIT framing'),EOFError('SIT channel closed')):
                self.client.request.side_effect=error
                with self.assertRaises(type(error)): self.service.event(self.incoming_sms(1))
    def test_a_malformed_sms_is_never_acknowledged(self):
        with patch.object(paths,'INBOX',self.root/'inbox'):
            with self.assertRaises(ValueError): self.service.event(self.incoming_sms(1,cut=3))
        self.client.request.assert_not_called()
    def test_a_failed_cs_sms_acknowledgement_is_not_fatal_either(self):
        packet=bytearray(self.incoming_sms(4)); struct.pack_into('<H',packet,2,0x010c)
        self.client.request.side_effect=app_service.ModemError(2,b'')
        with patch.object(paths,'INBOX',self.root/'inbox'): self.service.event(bytes(packet))
        self.assertEqual(self.client.request.call_args.args,(0x0102,struct.pack('<IBI',1,4,0)))
        self.assertEqual([m['text'] for m in self.service.dispatch(dict(action='sms-list'))],['hello'])
    def test_restart_does_not_retry_pending_sms(self):
        self.db.execute('INSERT INTO outgoing VALUES (?,?,?,?,?)',('a'*32,'digest','sending','',0)); self.db.commit()
        other=app_service.database(self.root/'db')
        self.assertEqual(other.execute('SELECT state FROM outgoing').fetchone()[0],'unknown'); other.close()

    def test_refused_tegu_gain_does_not_fail_call_signalling(self):
        self.service.settings['audio']['card'] = 'auto'
        self.client.request.side_effect = [bytes(4), b'']
        with patch.object(app_service, 'aoc_card', return_value=3), \
             patch.object(app_service, 'VoiceAudio') as route:
            route.return_value.__enter__.side_effect = app_service.AudioRefused('gain mismatch')
            call = self.service.dispatch(dict(action='dial', number='+12025550123'))
        self.assertEqual(self.service.calls[call['call']]['state'], 'dialing')
        self.assertEqual([c.args[0] for c in self.client.request.call_args_list], [0x0000, 0x0d00])
        self.assertIsNone(self.service.audio)

    def test_tegu_route_is_reported_as_speakerphone(self):
        self.service.audio = MagicMock(tegu=True)
        self.assertTrue(self.service.status()['audio']['speaker'])
        self.service.audio.tegu = False
        self.assertFalse(self.service.status()['audio']['speaker'])

    def test_failed_radio_off_still_requires_reboot_without_claiming_release(self):
        self.client.request.side_effect = TimeoutError()
        with patch.object(app_service, 'radio', side_effect=OSError()), \
             patch.object(app_service.cp, 'state', side_effect=OSError()), \
             patch('builtins.print') as printed:
            with self.assertRaisesRegex(RuntimeError, 'attended reboot required'):
                app_service.unconfirmed_release(self.client, 'hangup deadline expired')
        log = ' '.join(' '.join(map(str, call.args)) for call in printed.call_args_list)
        self.assertIn('hangup deadline expired', log)
        self.assertIn('radio-off failed: OSError', log)
        self.assertIn('radio unavailable (TimeoutError) CP unavailable', log)
        self.assertIn('leaving the modem running', log)

    def test_unconfirmed_release_during_socket_request_is_fatal(self):
        mine, theirs = socket.socketpair()
        self.addCleanup(mine.close)
        self.addCleanup(theirs.close)
        theirs.sendall(b'{"action":"status"}\n')
        self.service.dispatch = Mock(side_effect=app_service.UnconfirmedRelease('attended reboot required'))
        with self.assertRaises(app_service.UnconfirmedRelease):
            app_service.serve_one(self.service, mine, {os.getuid()})
        self.assertEqual(mine.fileno(), -1)
    def serve(self, request, leaves):
        mine, theirs = socket.socketpair()
        self.addCleanup(mine.close)
        self.addCleanup(theirs.close)
        theirs.sendall(request)
        if leaves:
            theirs.close()
        self.service.dispatch = Mock(return_value={})
        self.assertFalse(app_service.serve_one(self.service, mine, {os.getuid()}))
        return self.service.dispatch.call_count
    def test_dial_whose_requester_gave_up_is_not_placed(self):
        dial = b'{"action":"dial","number":"+12025550123"}\n'
        self.assertEqual(self.serve(dial, leaves=True), 0)
        self.assertEqual(self.serve(dial, leaves=False), 1)
    def test_hangup_counts_even_when_its_requester_left(self):
        self.assertEqual(self.serve(b'{"action":"hangup"}\n', leaves=True), 1)
    def test_ring_does_not_autoanswer_and_release_restores_audio(self):
        n=b'+12025550123'; body=struct.pack('<HBH',1,7,len(n))+n
        packet=struct.pack('<BBHHH',2,0,0x0d01,8+len(body),0)+body
        self.service.event(packet)
        self.client.request.assert_not_called()
        call=self.service.live()[0]
        self.assertEqual(call['state'],'ringing-in')
        audio=MagicMock(); self.service.audio=audio
        body=struct.pack('<HBBBBBBB',1,7,6,0,0,0,16,0)+bytes(2)
        self.service.event(struct.pack('<BBHHH',2,0,0x0d04,8+len(body),0)+body)
        audio.__exit__.assert_called_once()
        self.assertFalse(self.service.live())

    def test_keypad_only_targets_an_active_owned_call(self):
        call=self.service.new_call('+12025550123','outgoing','active',7)
        self.service.dispatch(dict(action='dtmf',id=call['id'],keys='5#'))
        self.assertEqual([c.args for c in self.client.request.call_args_list],[(0x0d0a,bytes([7,0,53])),(0x0d0a,bytes([7,0,35]))])
        call['state']='terminated'
        with self.assertRaises(RuntimeError): self.service.dispatch(dict(action='dtmf',id=call['id'],keys='5'))

    def test_screen_state_blocks_sleep_during_calls_and_only_caches_success(self):
        self.client.request.side_effect=TimeoutError()
        with self.assertRaises(TimeoutError):
            self.service.dispatch(dict(action='screen-state',on=False))
        self.assertIsNone(self.service.screen_on)
        self.client.request.side_effect=None
        self.service.dispatch(dict(action='screen-state',on=False))
        self.assertEqual([c.args for c in self.client.request.call_args_list[-2:]],
                         [(0x0902,bytes(4)),(0x0928,bytes(4))])
        count=self.client.request.call_count
        self.service.dispatch(dict(action='screen-state',on=False))
        self.assertEqual(count,self.client.request.call_count)
        self.service.new_call('+12025550123','incoming','ringing-in',7)
        with self.assertRaises(RuntimeError):
            self.service.dispatch(dict(action='screen-state',on=False))
        self.service.dispatch(dict(action='screen-state',on=True))
        self.assertEqual([c.args for c in self.client.request.call_args_list[-2:]],
                         [(0x0902,b'\x01\0\0\0'),(0x0928,b'\xff'*4)])
        with self.assertRaises(ValueError):
            self.service.dispatch(dict(action='screen-state',on=2))

    def test_failed_filter_does_not_hide_partial_screen_change(self):
        self.service.screen_on=True
        self.client.request.side_effect=[b'',TimeoutError()]
        with self.assertRaises(TimeoutError):
            self.service.dispatch(dict(action='screen-state',on=False))
        self.assertIsNone(self.service.screen_on)
        self.client.request.side_effect=None
        self.service.dispatch(dict(action='screen-state',on=True))
        self.assertTrue(self.service.screen_on)
        self.client.request.assert_called_with(0x0928,b'\xff'*4,timeout=5)

    def test_the_modem_follows_the_panel(self):
        light=self.root/'backlight'/'panel'; light.mkdir(parents=True)
        power=light/'bl_power'
        def at(t, value=None):
            if value is not None: power.write_text(value+'\n')
            self.client.request.reset_mock()
            self.service.follow_screen(now=t)
            return [c.args for c in self.client.request.call_args_list]
        with patch.object(app_service,'BACKLIGHT',self.root/'backlight'), patch('builtins.print'):
            # Off by default: nothing is sent, and the sleep hook's request
            # is answered without a word to the modem.
            self.assertFalse(app_service.Service(self.client,self.db,paths.config(self.root/'none.conf')).follow)
            self.service.follow=False
            power.write_text('4\n')
            self.assertEqual(at(0),[])
            self.assertEqual(self.service.dispatch(dict(action='screen-state',on=False,hold=10)),
                             dict(screen_on=None,following=False))
            self.client.request.assert_not_called()
            self.service.follow=True
            self.assertEqual(at(0,'0'),[(0x0902,b'\x01\0\0\0'),(0x0928,b'\xff'*4)])
            self.assertEqual(at(1,'4'),[])                        # checked every 2 s
            self.assertEqual(at(2),[(0x0902,bytes(4)),(0x0928,bytes(4))])
            self.assertEqual(at(4),[])                            # no change, no request
            self.assertEqual(at(6,'0'),[(0x0902,b'\x01\0\0\0'),(0x0928,b'\xff'*4)])
            # During a call the reports stay on.
            call=self.service.new_call('+12025550123','incoming','ringing-in',7)
            self.assertEqual(at(8,'4'),[])
            call['state']='terminated'
            self.assertEqual(at(10),[(0x0902,bytes(4)),(0x0928,bytes(4))])
            # A failed request waits 30 s.
            self.client.request.side_effect=TimeoutError()
            at(12,'0'); self.assertIsNone(self.service.screen_on)
            self.client.request.side_effect=None
            self.assertEqual(at(20),[])
            self.assertEqual(at(42),[(0x0902,b'\x01\0\0\0'),(0x0928,b'\xff'*4)])
            # No backlight that reads: nothing is guessed.
            power.unlink()
            self.assertEqual(at(50),[])
            self.assertTrue(self.service.screen_on)
            # The sleep hook's "off" holds against a lit panel, then lapses.
            power.write_text('0\n')
            with patch.object(app_service.time,'monotonic',return_value=100):
                self.service.dispatch(dict(action='screen-state',on=False,hold=10))
            self.assertFalse(self.service.screen_on)
            self.assertEqual(at(105),[])
            self.assertEqual(at(110),[(0x0902,b'\x01\0\0\0'),(0x0928,b'\xff'*4)])
            for bad in (-1, 61, True, '5'):
                with self.assertRaises(ValueError):
                    self.service.dispatch(dict(action='screen-state',on=False,hold=bad))

    def test_public_state_has_no_numbers(self):
        self.service.new_call('+12025550123','incoming','ringing-in',7)
        state=json.loads((self.root/'state.json').read_text())
        self.assertNotIn('2025550123',json.dumps(state))
        self.assertEqual(state['calls'],[dict(state='ringing-in',direction='incoming')])
        self.assertEqual((self.root/'state.json').stat().st_mode&0o777,0o644)

    def test_operator_name_is_display_only_and_defensive(self):
        payload=bytearray(0x77-12); payload[:6]=b'00101#'; payload[6:10]=b'Test'
        self.assertEqual(app_service.operator_name(bytes(payload)),dict(plmn='00101',operator='Test'))
        self.assertEqual(app_service.operator_name(bytes(8)),dict(plmn='',operator=''))

    def reg_failed(self, domain, cause, additional):
        packet = bytearray(0x11 + 8)
        struct.pack_into('<BBHH', packet, 0, 2, 0, 0x074a, len(packet))
        packet[8:14] = b'00101#'
        packet[0x0e:0x11] = bytes([domain, cause, additional])
        packet[0x11:] = b'\x12\x34\x56\x78\x9a\xbc\xde\xf0'   # cell identity: never shown
        return bytes(packet)

    def test_registration_failure_is_logged_with_codes_only(self):
        self.assertEqual(app_service.registration_failure(self.reg_failed(1, 10, 0xff)), ('CS+PS', 10, None))
        self.assertEqual(app_service.registration_failure(self.reg_failed(3, 0xff, 0)), ('PS', None, 0))
        with patch('builtins.print') as out:
            self.service.event(self.reg_failed(3, 7, 0))
        line = ' '.join(str(a) for a in out.call_args.args)
        self.assertEqual(line, 'Registration failed: domain PS cause 7 additional cause 0')
        self.assertEqual(self.service.next_poll, 0)
        with self.assertRaises(ValueError):
            app_service.registration_failure(bytes(0x10))

    def test_registration_changes_are_logged_once_each(self):
        replies = {0x0200: bytes(3), 0x0801: struct.pack('<I', 2), 0x0702: bytes(0x77 - 12)}
        states = [bytes([1, 0, 0, 14]), bytes([1, 0, 0, 14]), bytes([0, 0, 0, 14]), bytes([3, 7, 0, 14])]
        lines = []
        for ps in states:
            replies[0x0701] = ps
            self.client.request.side_effect = lambda ident, *a, **k: replies[ident]
            self.service.next_poll = 0
            with patch('builtins.print') as out:
                self.service.poll()
            lines += [' '.join(str(x) for x in c.args) for c in out.call_args_list
                      if c.args and c.args[0] == 'Packet registration:']
        self.assertEqual(lines, ['Packet registration: home (state 1), reject 0, RAT 14',
                                 'Packet registration: not-registered (state 0), reject 0, RAT 14',
                                 'Packet registration: denied (state 3), reject 7, RAT 14'])

    def signal_packet(self, mask, rsrp):
        payload = bytearray(2 + 0xc4)
        struct.pack_into('<H', payload, 0, mask)
        struct.pack_into('<I', payload, 2 + 0x3c, 13)        # LTE signal strength
        struct.pack_into('<I', payload, 2 + 0x40, rsrp)
        return struct.pack('<BBHH', 2, 0, 0x0906, 8 + len(payload)) + bytes(2) + bytes(payload)

    def test_radio_state_10_is_on(self):
        self.assertEqual(app_service.RADIO[10], 'on')

    def poll_with(self, radio, ps):
        def request(ident, *args, **kwargs):
            if ident == 0x0801:
                return struct.pack('<I', radio)
            if ident == 0x0701:
                if ps is None:
                    raise TimeoutError()
                return bytes([ps, 0, 0, 14])
            raise TimeoutError()
        self.client.request.side_effect = request
        self.service.next_poll = 0
        self.service.publish = Mock()
        with patch('builtins.print'):
            self.service.poll()
        return self.service.radio

    def test_registered_modem_reading_radio_1_is_on(self):
        self.assertEqual(self.poll_with(1, 1), 'on')
        self.assertEqual(self.poll_with(1, 5), 'on')

    def test_radio_1_stays_off_without_a_registration_read_this_poll(self):
        self.service.net['reg'] = 'home'                  # stale from an earlier poll
        self.assertEqual(self.poll_with(0, None), 'off')
        self.assertEqual(self.poll_with(1, None), 'off')
        self.assertEqual(self.poll_with(1, 0), 'off')

    def test_radio_10_is_on_unregistered_too(self):
        self.assertEqual(self.poll_with(10, 0), 'on')

    def test_lte_rsrp_and_signal_percent(self):
        self.assertEqual(app_service.lte_rsrp(self.signal_packet(4, 109)[8:]), -109)
        self.assertIsNone(app_service.lte_rsrp(self.signal_packet(0, 109)[8:]))       # no LTE bit
        self.assertIsNone(app_service.lte_rsrp(self.signal_packet(4, 0)[8:]))         # not measured
        self.assertIsNone(app_service.lte_rsrp(self.signal_packet(4, 0x7fffffff)[8:]))
        self.assertIsNone(app_service.lte_rsrp(bytes(20)))
        self.assertEqual([app_service.signal_percent(r) for r in (-140, -109, -92, -44, -30, None)],
                         [0, 32, 50, 100, 100, 0])

    def test_signal_indication_reaches_status_while_registered(self):
        self.service.net['reg'] = 'home'
        self.service.event(self.signal_packet(4, 92))
        self.assertEqual(self.service.status()['modem']['signal'], 50)
        self.service.net['reg'] = 'not-registered'
        self.assertEqual(self.service.status()['modem']['signal'], 0)

    def test_network_state_indication_brings_the_poll_forward(self):
        import time
        self.service.next_poll = time.monotonic() + 30
        self.service.event(struct.pack('<BBHH', 2, 0, 0x070e, 8))
        self.assertLessEqual(self.service.next_poll, time.monotonic() + 5)

    def test_unconfirmed_release_turns_radio_off_and_keeps_call_ownership(self):
        call=self.service.new_call('+12025550123','outgoing','active',7)
        self.client.request.return_value = struct.pack('<I', 1)
        with patch.object(app_service, 'radio') as radio, \
             patch.object(app_service.cp, 'state', return_value=app_service.cp.ONLINE):
            self.service.dispatch(dict(action='hangup',id=call['id']))
            radio.assert_not_called()
            self.service.release_by[call['id']]=(0.001,False)
            with self.assertRaises(app_service.UnconfirmedRelease): self.service.pump()
            radio.assert_called_once_with(False)
        self.assertTrue(self.service.release_unconfirmed)
        self.assertEqual(self.service.live(), [call])
        self.assertTrue(json.loads((self.root/'active.json').read_text()))


class AnswerOnceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.paths = patch.object(paths, 'RUN', self.root); self.paths.start()
        self.db = app_service.database(self.root/'db')
        self.client = Mock(); self.client.next_indication.return_value = None
        self.service = app_service.Service(self.client, self.db)
        self.service.ready = Mock()
        self.service.audio_start = Mock()
        self.call = self.service.new_call('+12025550123', 'incoming', 'ringing-in', 3)

    def tearDown(self):
        self.db.close(); self.paths.stop(); self.tmp.cleanup()

    def answers(self):
        return [c for c in self.client.request.call_args_list if c.args and c.args[0] == 0x0d02]

    def test_a_second_accept_while_answering_is_not_sent(self):
        self.client.request.return_value = b''
        self.service.dispatch(dict(action='accept', id=self.call['id']))
        self.service.dispatch(dict(action='accept', id=self.call['id']))   # still ringing-in: no state yet
        self.assertEqual(len(self.answers()), 1)
        self.assertEqual(self.service.release_by, {})

    def test_a_refused_answer_arms_no_release_deadline(self):
        self.client.request.side_effect = app_service.ModemError(2, b'')
        with self.assertRaises(app_service.ModemError):
            self.service.dispatch(dict(action='accept', id=self.call['id']))
        self.assertEqual(self.service.release_by, {})
        self.client.request.side_effect = None
        self.client.request.return_value = b''
        self.service.dispatch(dict(action='accept', id=self.call['id']))   # may be tried again
        self.assertEqual(len(self.answers()), 2)

    def test_an_answer_with_no_reply_still_arms_it(self):
        self.client.request.side_effect = TimeoutError('SIT AIMS_ANSWER')
        with self.assertRaises(TimeoutError):
            self.service.dispatch(dict(action='accept', id=self.call['id']))
        self.assertIn(self.call['id'], self.service.release_by)


class ReleaseDeadlineTests(unittest.TestCase):
    """The 12 s after which an unresolved call switches the radio off: per
    call, and over once the modem says how a late dial or answer ended up."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.now = 1000.0
        self.patches = [patch.object(paths, 'RUN', self.root), patch.object(app_service, 'radio'),
                        patch.object(app_service.cp, 'state', return_value=app_service.cp.ONLINE),
                        patch.object(app_service.time, 'monotonic', lambda: self.now)]
        _, self.radio, _, _ = [p.start() for p in self.patches]
        self.db = app_service.database(self.root/'db')
        self.client = Mock(); self.client.next_indication.return_value = None
        self.client.request.return_value = bytes(4)
        self.service = app_service.Service(self.client, self.db)
        self.service.ready = Mock()
        self.service.audio_start = Mock(); self.service.audio_stop = Mock()

    def tearDown(self):
        for p in self.patches: p.stop()
        self.db.close(); self.tmp.cleanup()

    def status(self, mid, state, cause=0):
        self.service.event(struct.pack('<BBHHH', 2, 0, 0x0d04, 20, 0)
                           + struct.pack('<HBBBBBB', 1, mid, state, 0, 0, 0, cause) + bytes(4))

    def later(self):
        self.now += 13
        self.service.pump()

    def two_calls(self):
        return (self.service.new_call('+12025550123', 'outgoing', 'active', 1),
                self.service.new_call('+12025550124', 'incoming', 'ringing-in', 2))

    def test_declining_a_second_call_leaves_the_first_alone(self):
        first, second = self.two_calls()
        self.service.dispatch(dict(action='hangup', id=second['id']))
        self.status(2, 6, 16)
        self.later()
        self.radio.assert_not_called()
        self.assertEqual(self.service.live(), [first])
        self.service.audio_stop.assert_not_called()

    def test_ending_the_first_call_leaves_the_second_ringing(self):
        first, second = self.two_calls()
        self.service.dispatch(dict(action='hangup', id=first['id']))
        self.status(1, 6, 16)
        self.later()
        self.radio.assert_not_called()
        self.assertEqual(self.service.live(), [second])

    def test_one_of_two_hang_ups_never_confirmed_is_still_fatal(self):
        first, second = self.two_calls()
        self.service.dispatch(dict(action='hangup', id=first['id']))
        self.service.dispatch(dict(action='hangup', id=second['id']))
        self.status(2, 6, 16)
        with self.assertRaises(app_service.UnconfirmedRelease): self.later()
        self.radio.assert_called_once_with(False)
        self.assertEqual(self.service.live(), [first])

    def late_dial(self):
        self.client.request.side_effect = [bytes(4), TimeoutError()]
        with self.assertRaises(RuntimeError):
            self.service.dispatch(dict(action='dial', number='+12025550123'))
        self.client.request.side_effect = None

    def test_a_dial_with_a_late_reply_that_rings_is_kept(self):
        self.late_dial()
        self.status(1, 3)
        self.later()
        self.status(1, 0)
        self.later()
        self.radio.assert_not_called()
        self.assertEqual([c['state'] for c in self.service.live()], ['active'])

    def test_a_dial_with_no_news_at_all_is_still_fatal(self):
        self.late_dial()
        with self.assertRaises(app_service.UnconfirmedRelease): self.later()

    def test_another_call_ringing_does_not_vouch_for_the_dial(self):
        self.late_dial()
        self.status(9, 4)
        with self.assertRaises(app_service.UnconfirmedRelease): self.later()

    def test_a_late_answer_does_not_undo_a_hang_up(self):
        call = self.service.new_call('+12025550123', 'incoming', 'ringing-in', 3)
        self.service.dispatch(dict(action='hangup', id=call['id']))
        self.client.request.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.service.dispatch(dict(action='accept', id=call['id']))
        self.status(3, 0)
        with self.assertRaises(app_service.UnconfirmedRelease): self.later()

    def late_answer(self):
        call = self.service.new_call('+12025550123', 'incoming', 'ringing-in', 3)
        self.client.request.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.service.dispatch(dict(action='accept', id=call['id']))
        self.client.request.side_effect = None
        return call

    def test_an_answer_with_a_late_reply_that_connects_is_kept(self):
        self.late_answer()
        self.status(3, 0)
        self.later()
        self.radio.assert_not_called()

    def test_an_answer_whose_call_only_rings_on_is_still_fatal(self):
        self.late_answer()
        self.status(3, 4)
        with self.assertRaises(app_service.UnconfirmedRelease): self.later()

    def test_a_hang_up_is_not_undone_by_a_late_active(self):
        call = self.late_answer()
        self.service.dispatch(dict(action='hangup', id=call['id']))
        self.status(3, 0)
        with self.assertRaises(app_service.UnconfirmedRelease): self.later()


class RefusedAudioTests(unittest.TestCase):
    def test_a_refused_audio_route_does_not_stop_the_call(self):
        import service as service_module
        svc = service_module.Service.__new__(service_module.Service)
        svc.audio = None
        svc.audio_error = ''
        svc.muted = False
        svc.settings = {'audio': {'card': 'auto', 'mic_boost_db': '6', 'earpiece': 'yes'}}
        import configparser
        cfg = configparser.ConfigParser()
        cfg.read_dict(svc.settings)
        svc.settings = cfg
        with patch.object(service_module, 'aoc_card', return_value=0), \
             patch.object(service_module.VoiceAudio, '__init__', return_value=None), \
             patch.object(service_module.VoiceAudio, '__enter__',
                          side_effect=RuntimeError('earpiece mode on failed: refused')):
            svc.audio_start()   # must not raise
        self.assertIsNone(svc.audio)
        self.assertIn('earpiece mode on failed', svc.audio_error)


    def test_a_failed_audio_cleanup_does_not_stop_the_service(self):
        import service as service_module
        svc = service_module.Service.__new__(service_module.Service)
        svc.audio_error = ''
        svc.muted = True
        class Broken:
            def __exit__(self, *a):
                raise RuntimeError('voice cleanup failed: earpiece mode off')
        svc.audio = Broken()
        svc.audio_stop()   # must not raise
        self.assertIsNone(svc.audio)
        self.assertFalse(svc.muted)
        self.assertIn('earpiece mode off', svc.audio_error)
