import types
import unittest
from unittest.mock import patch
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import semantic_session as subject


class FakeDriver:
    _instance = {}
    def __init__(self, target):
        self._client = types.SimpleNamespace(sock=None, local_port=10042)
        self._instance[target] = self


class Tests(unittest.TestCase):
    def test_exact_count_and_no_hidden_retry(self):
        calls=[]
        def driver(**selector):
            calls.append(selector)
            return types.SimpleNamespace(count=1)
        self.assertEqual(subject.wait_count(driver, {'id':'a'}, 1)['attempts'], 1)
        self.assertEqual(len(calls),1)

    def test_missing_deadline(self):
        with self.assertRaisesRegex(TimeoutError,'observed 0'):
            subject.wait_count(lambda **_:types.SimpleNamespace(count=0), {'id':'a'},1,timeout=0)

    def test_transport_error_is_not_timeout(self):
        def driver(**_):raise ConnectionError('disconnected')
        with self.assertRaises(ConnectionError):subject.wait_count(driver,{'id':'a'},1)

    def test_ambiguous_click_refused(self):
        from hmdriver2._uiobject import UiObject
        client = types.SimpleNamespace(invoke=lambda api,*args,**kwargs:
            types.SimpleNamespace(result=['Component#1','Component#2'] if api=='Driver.findComponents' else 'On#1'))
        with self.assertRaisesRegex(AssertionError,'observed 2'):
            subject.unique(lambda **kw:UiObject(client,**kw),{'id':'a'})

    def test_unique_uses_checked_component_without_second_search(self):
        from hmdriver2._uiobject import UiObject
        calls=[]
        def invoke(api,*args,**kwargs):
            calls.append((api,kwargs))
            if api=='Driver.findComponents':
                if sum(a=='Driver.findComponents' for a,_ in calls)>1:
                    raise AssertionError('A second search could observe a different component set')
                value=['Component#checked']
            elif api=='Component.getBounds':
                self.assertEqual(kwargs['this'],'Component#checked')
                value={'left':1,'top':2,'right':3,'bottom':4}
            else:value='On#1'
            return types.SimpleNamespace(result=value)
        obj=subject.unique(lambda **kw:UiObject(types.SimpleNamespace(invoke=invoke),**kw),{'id':'a'})
        self.assertEqual(obj.bounds.left,1)
        self.assertEqual([a for a,_ in calls],['On.id','Driver.findComponents','Component.getBounds'])

    def test_unique_missing_does_not_bind_a_component(self):
        from hmdriver2._uiobject import UiObject
        client=types.SimpleNamespace(invoke=lambda api,*args,**kwargs:
            types.SimpleNamespace(result=None if api=='Driver.findComponents' else 'On#1'))
        with self.assertRaisesRegex(AssertionError,'observed 0'):
            subject.unique(lambda **kw:UiObject(client,**kw),{'id':'a'})

    def test_compound_selector_refused(self):
        with self.assertRaises(ValueError):subject.wait_count(None,{'id':'a','text':'b'},1)

    def test_daemon_filter_excludes_shell_and_grep(self):
        self.assertEqual(subject.service_pids('shell 123 1 0 17:00:00 ? 00:00:01 uitest start-daemon singleness\n'
            'shell 124 1 0 17:00:00 ? 00:00:01 grep uitest start-daemon singleness\n'
            'shell 125 1 0 17:00:00 ? 00:00:01 sh -c ps | grep "uitest start-daemon singleness"'),{'123'})

    def test_restore_even_when_forward_cleanup_fails(self):
        from hmdriver2 import driver
        calls=[]
        ps_calls=0
        def hdc(path,target,*args):
            nonlocal ps_calls
            calls.append(args)
            if args==('shell','ps','-ef'):
                ps_calls+=1
                return 'shell 123 1 0 17:00:00 ? 00:00:01 uitest start-daemon singleness' if ps_calls==2 else ''
            if args[0]=='shell' and len(args)==2:return 'PRESENT'
            if args[0]=='fport':raise RuntimeError('forward failed')
            return ''
        with patch.object(driver,'Driver',FakeDriver),patch.object(subject,'hdc',hdc),patch.object(subject.importlib.metadata,'version',return_value='1.4.4'):
            with self.assertRaisesRegex(ValueError,'original') as caught:
                with subject.session('device:12345','hdc'):raise ValueError('original')
        restores=[c for c in calls if c[:2]==('shell','mv') and c[-1]=='/data/local/tmp/agent.so']
        self.assertEqual(len(restores),1)
        self.assertIn(('shell','kill','-9','123'),calls)
        self.assertIn('forward failed',caught.exception.__notes__[0])


if __name__=='__main__':unittest.main()
