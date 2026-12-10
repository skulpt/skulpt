import builtins
import sys
import types
import unittest


class TestBuiltinsModule(unittest.TestCase):
    def test_module_metadata(self):
        self.assertIsInstance(builtins, types.ModuleType)
        self.assertIs(sys.modules['builtins'], builtins)
        self.assertEqual(builtins.__name__, 'builtins')
        self.assertEqual(builtins.__package__, '')
        self.assertIsInstance(builtins.__doc__, str)
        self.assertEqual(repr(builtins), "<module 'builtins' (built-in)>")

    def test_core_entries_and_reserved_names(self):
        self.assertIs(builtins.int, int)
        self.assertIs(builtins.float, float)
        self.assertIs(builtins.super, super)
        self.assertIs(builtins.len, len)
        self.assertIs(builtins.open, open)
        self.assertIs(builtins.print, print)
        self.assertIs(builtins.ord, ord)
        self.assertIs(builtins.ValueError, ValueError)
        self.assertIs(builtins.__import__, __import__)

    def test_constants(self):
        self.assertIs(getattr(builtins, 'None'), None)
        self.assertIs(getattr(builtins, 'True'), True)
        self.assertIs(getattr(builtins, 'False'), False)
        self.assertIs(builtins.NotImplemented, NotImplemented)
        self.assertIs(builtins.Ellipsis, Ellipsis)
        self.assertIs(builtins.__debug__, True)
        self.assertIs(__debug__, True)

    def test_dict_and_dir_entries_are_valid_python_objects(self):
        names = set(dir(builtins))
        self.assertIn('int', names)
        self.assertIn('float', names)
        self.assertIn('super', names)
        self.assertIn('open', names)
        self.assertIn('None', names)
        self.assertIn('__name__', names)

        for key, value in builtins.__dict__.items():
            self.assertIsInstance(key, str)
            self.assertFalse(key.endswith('_$rw$'), key)
            # Every exposed entry must be a real Python object supporting repr().
            self.assertIsInstance(repr(value), str)

        for py2_only in ('xrange', 'unicode', 'basestring', 'reduce', 'raw_input', 'unichr', 'long'):
            self.assertFalse(hasattr(builtins, py2_only), py2_only)
            self.assertNotIn(py2_only, builtins.__dict__)

    def test_live_attribute_mutation_and_deletion(self):
        attr = '_test_builtins_live_attr'
        self.assertFalse(hasattr(builtins, attr))
        builtins._test_builtins_live_attr = 12345
        try:
            self.assertTrue(hasattr(builtins, attr))
            self.assertEqual(builtins.__dict__[attr], 12345)
            self.assertEqual(_test_builtins_live_attr, 12345)
        finally:
            delattr(builtins, attr)

        self.assertFalse(hasattr(builtins, attr))
        self.assertNotIn(attr, builtins.__dict__)
        self.assertNotIn(attr, dir(builtins))
        with self.assertRaises(NameError):
            _ = _test_builtins_live_attr
        with self.assertRaises(AttributeError):
            delattr(builtins, attr)

    def test_live_dict_mutation_and_deletion(self):
        key = '_test_builtins_dict_key'
        builtins.__dict__[key] = 'hello'
        try:
            self.assertEqual(getattr(builtins, key), 'hello')
            self.assertEqual(_test_builtins_dict_key, 'hello')
        finally:
            del builtins.__dict__[key]

        self.assertFalse(hasattr(builtins, key))
        self.assertNotIn(key, builtins.__dict__)
        with self.assertRaises(KeyError):
            del builtins.__dict__[key]

    def test_override_existing_builtin_affects_bare_lookup(self):
        orig_ord = builtins.ord
        builtins.ord = lambda ch: 999
        try:
            self.assertEqual(ord('a'), 999)
            self.assertEqual(builtins.ord('a'), 999)
        finally:
            builtins.ord = orig_ord

        self.assertEqual(ord('a'), 97)

        # Reserved-word builtin attribute can be replaced/deleted and restored
        orig_int = builtins.int
        try:
            del builtins.int
            self.assertFalse(hasattr(builtins, 'int'))
            self.assertNotIn('int', builtins.__dict__)
        finally:
            builtins.int = orig_int
        self.assertIs(builtins.int, int)

        # pop() and copy() on builtins.__dict__
        builtins._test_pop_key = 7
        self.assertEqual(builtins.__dict__.pop('_test_pop_key'), 7)
        self.assertFalse(hasattr(builtins, '_test_pop_key'))
        snap = builtins.__dict__.copy()
        snap['_only_in_copy'] = 1
        self.assertFalse(hasattr(builtins, '_only_in_copy'))

    def test_star_import_skips_disabled_and_deleted_entries(self):
        builtins._test_star_deleted = 'gone'
        del builtins._test_star_deleted

        ns = {'xrange': 42, '_test_star_deleted': 'kept'}
        exec('from builtins import *', ns)
        self.assertEqual(ns['xrange'], 42)
        self.assertEqual(ns['_test_star_deleted'], 'kept')
        self.assertIs(ns['int'], int)
        self.assertIs(ns['len'], len)

    def test_literals_and_functions_survive_builtin_deletion(self):
        saved = {}
        names = ('list', 'dict', 'tuple', 'set', 'slice', 'str')
        for name in names:
            saved[name] = getattr(builtins, name)
        try:
            for name in names:
                delattr(builtins, name)

            x = 1
            lst = [x, 2]
            dct = {'a': x}
            tup = (x, 2)
            st = {x, 2}
            comp = [i for i in (1, 2)]
            sl = (1, 2, 3)[0:2]

            def fn(**kw):
                return kw

            fn_res = fn(k=3)
        finally:
            for name, value in saved.items():
                setattr(builtins, name, value)

        self.assertEqual(lst, [1, 2])
        self.assertEqual(dct, {'a': 1})
        self.assertEqual(tup, (1, 2))
        self.assertEqual(st, {1, 2})
        self.assertEqual(comp, [1, 2])
        self.assertEqual(sl, (1, 2))
        self.assertEqual(fn_res, {'k': 3})

    def test_debug_is_compile_time_constant(self):
        orig = builtins.__debug__
        setattr(builtins, '__debug__', False)
        try:
            self.assertIs(builtins.__debug__, False)
            self.assertIs(__debug__, True)
        finally:
            setattr(builtins, '__debug__', orig)

    def test_dict_setitem_key_does_not_break_setattr(self):
        builtins.__dict__['dict$setItem'] = None
        try:
            builtins._test_after_dict_setitem = 5
            self.assertEqual(builtins._test_after_dict_setitem, 5)
        finally:
            if hasattr(builtins, '_test_after_dict_setitem'):
                del builtins._test_after_dict_setitem
            del builtins.__dict__['dict$setItem']


if __name__ == '__main__':
    unittest.main()
