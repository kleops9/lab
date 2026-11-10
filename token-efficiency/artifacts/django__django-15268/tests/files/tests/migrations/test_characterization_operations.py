from django.db import connection, migrations, models
from django.db.migrations.operations.base import Operation
from django.db.migrations.state import ProjectState
from django.test import SimpleTestCase, TransactionTestCase


def make_state():
    state = ProjectState()
    create = migrations.CreateModel(
        'Pony', [('id', models.AutoField(primary_key=True)), ('weight', models.IntegerField())],
    )
    create.state_forwards('app', state)
    return state


class StateTests(SimpleTestCase):
    def test_create_model_state_and_describe(self):
        state = make_state()
        self.assertIn(('app', 'pony'), state.models)
        op = migrations.CreateModel('Pony', [])
        self.assertEqual(op.describe(), 'Create model Pony')
        self.assertEqual(op.migration_name_fragment, 'pony')

    def test_create_model_deconstruct(self):
        op = migrations.CreateModel('Pony', [('id', models.AutoField(primary_key=True))], options={'x': 1})
        name, args, kwargs = op.deconstruct()
        self.assertEqual(name, 'CreateModel')
        self.assertEqual(args, [])
        self.assertEqual(kwargs['name'], 'Pony')
        self.assertEqual(kwargs['options'], {'x': 1})
        self.assertNotIn('bases', kwargs)

    def test_create_model_default_bases_and_managers(self):
        op = migrations.CreateModel('Pony', [])
        self.assertEqual(op.bases, (models.Model,))
        self.assertEqual(op.managers, [])

    def test_create_model_duplicate_field_names_rejected(self):
        with self.assertRaisesMessage(ValueError, 'Found duplicate value'):
            migrations.CreateModel('Pony', [('a', models.IntegerField()), ('a', models.IntegerField())])

    def test_create_model_bases_must_be_unique(self):
        with self.assertRaises(ValueError):
            migrations.CreateModel('Pony', [], bases=(models.Model, models.Model))

    def test_delete_model(self):
        state = make_state()
        op = migrations.DeleteModel('Pony')
        op.state_forwards('app', state)
        self.assertNotIn(('app', 'pony'), state.models)
        self.assertEqual(op.describe(), 'Delete model Pony')

    def test_rename_model(self):
        state = make_state()
        op = migrations.RenameModel('Pony', 'Horse')
        op.state_forwards('app', state)
        self.assertIn(('app', 'horse'), state.models)
        self.assertNotIn(('app', 'pony'), state.models)
        self.assertEqual(op.describe(), 'Rename model Pony to Horse')
        self.assertEqual(op.old_name_lower, 'pony')
        self.assertEqual(op.new_name_lower, 'horse')

    def test_alter_model_table_and_options(self):
        state = make_state()
        migrations.AlterModelTable('Pony', 'custom').state_forwards('app', state)
        self.assertEqual(state.models['app', 'pony'].options['db_table'], 'custom')
        migrations.AlterModelOptions('Pony', {'ordering': ['weight'], 'bogus': 1}).state_forwards('app', state)
        options = state.models['app', 'pony'].options
        self.assertEqual(options['ordering'], ['weight'])
        self.assertEqual(options['bogus'], 1)
        migrations.AlterModelOptions('Pony', {}).state_forwards('app', state)
        self.assertNotIn('ordering', state.models['app', 'pony'].options)

    def test_add_alter_rename_remove_field(self):
        state = make_state()
        migrations.AddField('Pony', 'pink', models.BooleanField(default=True)).state_forwards('app', state)
        self.assertIn('pink', dict(state.models['app', 'pony'].fields))
        migrations.AlterField('Pony', 'pink', models.IntegerField()).state_forwards('app', state)
        self.assertIsInstance(dict(state.models['app', 'pony'].fields)['pink'], models.IntegerField)
        migrations.RenameField('Pony', 'pink', 'blue').state_forwards('app', state)
        fields = dict(state.models['app', 'pony'].fields)
        self.assertIn('blue', fields)
        self.assertNotIn('pink', fields)
        migrations.RemoveField('Pony', 'blue').state_forwards('app', state)
        self.assertNotIn('blue', dict(state.models['app', 'pony'].fields))

    def test_field_operation_name_case_insensitive(self):
        op = migrations.AddField('Pony', 'Pink', models.IntegerField())
        self.assertEqual(op.model_name_lower, 'pony')
        self.assertEqual(op.name_lower, 'pink')
        self.assertTrue(op.is_same_model_operation(migrations.RemoveField('PONY', 'x')))
        self.assertTrue(op.is_same_field_operation(migrations.RemoveField('pony', 'PINK')))
        self.assertEqual(op.describe(), 'Add field Pink to Pony')
        self.assertEqual(op.migration_name_fragment, 'pony_pink')

    def test_add_field_deconstruct_preserve_default(self):
        op = migrations.AddField('Pony', 'f', models.IntegerField(default=1), preserve_default=False)
        self.assertIs(op.deconstruct()[2]['preserve_default'], False)
        op = migrations.AddField('Pony', 'f', models.IntegerField(default=1))
        self.assertNotIn('preserve_default', op.deconstruct()[2])

    def test_index_and_constraint_operations(self):
        state = make_state()
        idx = models.Index(fields=['weight'], name='w_idx')
        migrations.AddIndex('Pony', idx).state_forwards('app', state)
        self.assertEqual([i.name for i in state.models['app', 'pony'].options['indexes']], ['w_idx'])
        migrations.RemoveIndex('Pony', 'w_idx').state_forwards('app', state)
        self.assertEqual(state.models['app', 'pony'].options['indexes'], [])
        c = models.CheckConstraint(check=models.Q(weight__gt=0), name='pos')
        migrations.AddConstraint('Pony', c).state_forwards('app', state)
        self.assertEqual(len(state.models['app', 'pony'].options['constraints']), 1)
        migrations.RemoveConstraint('Pony', 'pos').state_forwards('app', state)
        self.assertEqual(state.models['app', 'pony'].options['constraints'], [])

    def test_run_python_validation_and_reversible(self):
        with self.assertRaisesMessage(ValueError, 'RunPython must be supplied with a callable'):
            migrations.RunPython('nope')
        with self.assertRaisesMessage(ValueError, 'RunPython must be supplied with callable'):
            migrations.RunPython(lambda a, s: None, 'nope')
        self.assertFalse(migrations.RunPython(lambda a, s: None).reversible)
        self.assertTrue(migrations.RunPython(lambda a, s: None, migrations.RunPython.noop).reversible)
        self.assertIsNone(migrations.RunPython.noop(None, None))

    def test_run_sql_reversible_and_noop(self):
        self.assertFalse(migrations.RunSQL('select 1').reversible)
        self.assertTrue(migrations.RunSQL('select 1', 'select 2').reversible)
        self.assertEqual(migrations.RunSQL.noop, '')
        self.assertEqual(migrations.RunSQL('s').describe(), 'Raw SQL operation')

    def test_run_sql_state_operations(self):
        state = ProjectState()
        sub = migrations.CreateModel('A', [])
        migrations.RunSQL('select 1', state_operations=[sub]).state_forwards('app', state)
        self.assertIn(('app', 'a'), state.models)

    def test_separate_database_and_state(self):
        state = ProjectState()
        op = migrations.SeparateDatabaseAndState(state_operations=[migrations.CreateModel('A', [])])
        op.state_forwards('app', state)
        self.assertIn(('app', 'a'), state.models)
        self.assertEqual(op.describe(), 'Custom state/database change combination')
        self.assertEqual(op.deconstruct()[0], 'SeparateDatabaseAndState')

    def test_base_operation_defaults(self):
        op = Operation()
        self.assertTrue(op.reversible)
        self.assertTrue(op.reduces_to_sql)
        self.assertFalse(op.atomic)
        self.assertFalse(op.elidable)
        with self.assertRaises(NotImplementedError):
            op.state_forwards('a', ProjectState())
        with self.assertRaises(NotImplementedError):
            op.database_forwards('a', None, None, None)

    def test_operation_construction_captures_args(self):
        op = migrations.RenameField('Pony', 'a', 'b')
        self.assertEqual(op._constructor_args, (('Pony', 'a', 'b'), {}))
        self.assertEqual(op.deconstruct(), (
            'RenameField', [], {'model_name': 'Pony', 'old_name': 'a', 'new_name': 'b'},
        ))


class ReduceTests(SimpleTestCase):
    def test_create_then_delete_reduces_to_nothing(self):
        self.assertEqual(migrations.CreateModel('A', []).reduce(migrations.DeleteModel('A'), 'app'), [])

    def test_create_then_add_field_merges(self):
        create = migrations.CreateModel('A', [])
        res = create.reduce(migrations.AddField('A', 'f', models.IntegerField()), 'app')
        self.assertEqual(len(res), 1)
        self.assertEqual([n for n, _ in res[0].fields], ['f'])

    def test_create_then_rename_model(self):
        res = migrations.CreateModel('A', []).reduce(migrations.RenameModel('A', 'B'), 'app')
        self.assertEqual(res[0].name, 'B')

    def test_add_then_remove_field(self):
        add = migrations.AddField('A', 'f', models.IntegerField())
        self.assertEqual(add.reduce(migrations.RemoveField('A', 'f'), 'app'), [])

    def test_alter_field_then_remove(self):
        alter = migrations.AlterField('A', 'f', models.IntegerField())
        res = alter.reduce(migrations.RemoveField('A', 'f'), 'app')
        self.assertEqual(len(res), 1)
        self.assertIsInstance(res[0], migrations.RemoveField)

    def test_rename_field_chain(self):
        res = migrations.RenameField('A', 'a', 'b').reduce(migrations.RenameField('A', 'b', 'c'), 'app')
        self.assertEqual((res[0].old_name, res[0].new_name), ('a', 'c'))

    def test_alter_model_table_reduces(self):
        res = migrations.AlterModelTable('A', 't1').reduce(migrations.AlterModelTable('A', 't2'), 'app')
        self.assertEqual(res[0].table, 't2')


class DatabaseTests(TransactionTestCase):
    available_apps = []

    def test_create_and_delete_model_roundtrip(self):
        op = migrations.CreateModel('Pony', [('id', models.AutoField(primary_key=True))])
        old = ProjectState()
        new = old.clone()
        op.state_forwards('chr', new)
        with connection.schema_editor() as editor:
            op.database_forwards('chr', editor, old, new)
        self.assertIn('chr_pony', connection.introspection.table_names())
        with connection.schema_editor() as editor:
            op.database_backwards('chr', editor, new, old)
        self.assertNotIn('chr_pony', connection.introspection.table_names())

    def test_run_python_forwards_and_backwards(self):
        calls = []
        op = migrations.RunPython(lambda a, s: calls.append('f'), lambda a, s: calls.append('b'))
        state = ProjectState()
        with connection.schema_editor() as editor:
            op.database_forwards('chr', editor, state, state)
            op.database_backwards('chr', editor, state, state)
        self.assertEqual(calls, ['f', 'b'])

    def test_run_python_irreversible_raises(self):
        op = migrations.RunPython(lambda a, s: None)
        state = ProjectState()
        with connection.schema_editor() as editor:
            with self.assertRaises(NotImplementedError):
                op.database_backwards('chr', editor, state, state)

    def test_run_sql_executes(self):
        op = migrations.RunSQL('CREATE TABLE chr_t (id integer)', 'DROP TABLE chr_t')
        state = ProjectState()
        with connection.schema_editor() as editor:
            op.database_forwards('chr', editor, state, state)
        self.assertIn('chr_t', connection.introspection.table_names())
        with connection.schema_editor() as editor:
            op.database_backwards('chr', editor, state, state)
        self.assertNotIn('chr_t', connection.introspection.table_names())
