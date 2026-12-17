import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import notifications

class PushTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.data=Path(self.tmp.name)
        self.patches=[patch.object(notifications,'DATA',self.data),patch.object(notifications,'DATABASE',self.data/'push.sqlite3'),patch.object(notifications,'PRIVATE_KEY',self.data/'private.pem')]
        for p in self.patches: p.start()
        notifications.init(); notifications.key()
    def tearDown(self):
        for p in reversed(self.patches): p.stop()
        self.tmp.cleanup()
    def subscription(self, host='fcm.googleapis.com'):
        return {'endpoint':'https://'+host+'/fake', 'keys':{'p256dh':'fake', 'auth':'fake'}}
    def test_queue_dedup_and_generic_message(self):
        notifications.subscribe(self.subscription())
        event_time=time.time()+1
        self.assertTrue(notifications.register_event('source:fictional',event_time))
        self.assertFalse(notifications.register_event('source:fictional',event_time))
        with patch.object(notifications,'webpush') as send:
            notifications.dispatch(); notifications.dispatch()
            self.assertEqual(send.call_count,1)
            self.assertNotIn('fictional',send.call_args.kwargs['data'])
        self.assertEqual(notifications.summary()['pending'],0)
    def test_failure_is_kept_for_retry(self):
        notifications.subscribe(self.subscription())
        notifications.register_event('source:retry',time.time()+1)
        with patch.object(notifications,'webpush',side_effect=OSError('network')):
            notifications.dispatch()
        self.assertEqual(notifications.summary()['pending'],1)
    def test_subscription_rejects_unknown_destination(self):
        with self.assertRaises(ValueError): notifications.subscribe(self.subscription('127.0.0.1'))
    def test_old_event_does_not_notify_new_device(self):
        notifications.subscribe(self.subscription())
        notifications.register_event('source:old',time.time()-3600)
        self.assertEqual(notifications.summary()['pending'],0)
