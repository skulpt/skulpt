import unittest


class NameErrorTests(unittest.TestCase):

    def test_name_error_has_name(self):
        try:
            bluch
        except NameError as exc:
            self.assertEqual("bluch", exc.name)


class AttributeErrorTests(unittest.TestCase):

    def test_attributes(self):
        # Setting 'attr' should not be a problem.
        exc = AttributeError('Ouch!')
        self.assertIsNone(exc.name)
        self.assertIsNone(exc.obj)

        sentinel = object()
        exc = AttributeError('Ouch', name='carry', obj=sentinel)
        self.assertEqual(exc.name, 'carry')
        self.assertIs(exc.obj, sentinel)

    def test_getattr_has_name_and_obj(self):
        class A:
            blech = None

        obj = A()
        try:
            obj.bluch
        except AttributeError as exc:
            self.assertEqual("bluch", exc.name)
            self.assertEqual(obj, exc.obj)
        try:
            object.__getattribute__(obj, "bluch")
        except AttributeError as exc:
            self.assertEqual("bluch", exc.name)
            self.assertEqual(obj, exc.obj)

    def test_getattr_has_name_and_obj_for_method(self):
        class A:
            def blech(self):
                return

        obj = A()
        try:
            obj.bluch()
        except AttributeError as exc:
            self.assertEqual("bluch", exc.name)
            self.assertEqual(obj, exc.obj)

class AttributeContextRegression(unittest.TestCase):
    # Objects/object.c:_PyObject_SetAttributeErrorContext; CPython checked.
    def test_user_exceptions_preserve_message_and_explicit_context(self):
        class A:
            def __getattribute__(self, name):
                raise AttributeError('manual')
        obj = A()
        for read in (lambda: obj.missing, lambda: getattr(obj, 'missing')):
            with self.assertRaises(AttributeError) as caught:
                read()
            self.assertEqual(str(caught.exception), 'manual')
            self.assertEqual(caught.exception.name, 'missing')
            self.assertIs(caught.exception.obj, obj)
        class B:
            def __getattr__(self, name):
                raise AttributeError('chosen', name='custom', obj=5)
        with self.assertRaises(AttributeError) as caught:
            B().missing
        self.assertEqual(str(caught.exception), 'chosen')
        self.assertEqual(caught.exception.name, 'custom')
        self.assertEqual(caught.exception.obj, 5)
        class C:
            def __getattribute__(self, name):
                raise AttributeError('explicit', name=None)
        with self.assertRaises(AttributeError) as caught:
            C().missing
        self.assertIsNone(caught.exception.name)
        self.assertIsNone(caught.exception.obj)

    def test_name_error_keywords_and_deletion(self):
        exc = NameError('missing', name='target')
        self.assertEqual(exc.args, ('missing',))
        self.assertEqual(exc.name, 'target')
        del exc.name
        self.assertIsNone(exc.name)
        with self.assertRaises(TypeError):
            NameError('missing', obj=1)
        self.assertEqual(UnboundLocalError('missing', name='local').name, 'local')

    def test_compiler_name_error_context(self):
        # DELETE_NAME / DELETE_GLOBAL NameError checks are not on master yet.
        for source in ('absent',
                       'def f():\n return absent\nf()',
                       'def outer():\n def inner():return absent\n inner()\n absent=1\nouter()'):
            with self.assertRaises(NameError) as caught:
                exec(source, {})
            self.assertEqual(caught.exception.name, 'absent')

    def test_context_setters_and_direct_descriptor_failure(self):
        class Error(AttributeError):
            def __setattr__(self, name, value):
                if name == 'name':
                    raise RuntimeError('blocked')
                super().__setattr__(name, value)
        class A:
            @property
            def broken(self):
                raise Error('manual')
        obj = A()
        with self.assertRaises(RuntimeError) as caught:
            obj.broken
        self.assertEqual(str(caught.exception), 'blocked')
        self.assertEqual(getattr(obj, 'broken', 'fallback'), 'fallback')
        with self.assertRaises(Error) as caught:
            object.__getattribute__(obj, 'broken')
        self.assertEqual(str(caught.exception), 'manual')
        self.assertIsNone(caught.exception.name)
        self.assertIsNone(caught.exception.obj)

if __name__ == '__main__': unittest.main()
