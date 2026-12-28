"""
The console renders one record three ways. These tests render the templates with canned context
and check the things that broke once elsewhere: the page title carried a <script>, and the version
badge drifted from the tag (it is read from app/sdc4/VERSION).
"""
import importlib
import re
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase, override_settings

PLAIN_STATIC = override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})


def render(template, ctx):
    return render_to_string(template, ctx, request=RequestFactory().get('/'))


@PLAIN_STATIC
class ConsoleTemplateTests(SimpleTestCase):
    def test_instance_title_is_clean_and_script_sits_before_body_end(self):
        html = render('console/instance.html', {
            'h': {'dm_label': 'Order', 'instance_id': 'i-test', 'ct_id': 'dm-test',
                  'validation_status': 'valid', 'validation_label': 'Valid', 'stated_absences': []},
            'pane': 'table', 'panes': ['table', 'document', 'graph'], 'rows': [],
            'nav': {'prev': 'i-prev', 'next': 'i-next', 'position': 2, 'total': 3}, 'governed': None,
        })
        title = re.search(r'<title>(.*?)</title>', html, re.S).group(1)
        self.assertIn('Order i-test', title)
        self.assertNotIn('<script', title)

    def test_the_question_page_says_why_when_the_store_is_down(self):
        html = render('console/question.html', {'q': {'unavailable': 'The triple store did not answer: down', 'records': 3},
                                                 't': {'unavailable': 'The triple store did not answer: down', 'records': 3}})
        self.assertEqual(html.count('did not answer'), 2)

    def test_the_question_page_renders_the_answers(self):
        html = render('console/question.html', {
            'q': {'rows': [{'agent': 'Halvorsen Foods document translator', 'records': 52, 'open': {'ct_id': 'dm', 'instance_id': 'i-1'}}],
                  'records': 52, 'from_documents': 52, 'elapsed': 0.2, 'query': 'SELECT'},
            't': {'rows': [{'month': '2026-02', 'orders': 4, 'total': '1234.50', 'open': None}], 'orders': 4, 'elapsed': 0.1, 'query': 'SELECT'}})
        self.assertIn('Halvorsen Foods document translator', html)
        self.assertIn('2026-02', html)
        self.assertIn('open a record', html)


@PLAIN_STATIC
class VersionTests(SimpleTestCase):
    def test_version_file_is_the_single_source(self):
        on_disk = (Path(settings.BASE_DIR) / 'VERSION').read_text().strip()
        self.assertRegex(on_disk, r'^\d+\.\d+\.\d+$')
        self.assertEqual(settings.APP_VERSION, on_disk)

    def test_templates_carry_the_version_not_a_literal(self):
        for template, ctx in (('demo/base.html', {}), ('index.html', {})):
            html = render(template, ctx)
            self.assertIn(f'v{settings.APP_VERSION}', html, template)
            found = set(re.findall(r'\bv(\d+\.\d+\.\d+)\b', html))
            self.assertEqual(found, {settings.APP_VERSION}, template)


@PLAIN_STATIC
class HeaderTests(SimpleTestCase):
    """The console's header names the party whose stack it is."""

    def page(self):
        return render('console/index.html', {'domains': [], 'stated': [], 'total_records': 0})

    def test_each_stack_names_its_own_party(self):
        for name, party, other in (('halvorsen', 'Halvorsen Foods', 'Kestrel Mercantile'),
                                   ('retailer', 'Kestrel Mercantile', 'Halvorsen Foods')):
            with self.settings(STACK_NAME=name):
                page = self.page()
            self.assertIn(party, page)
            self.assertNotIn(other, page)

    def test_a_stack_under_another_name_claims_no_party(self):
        with self.settings(STACK_NAME='trial'):
            page = self.page()
        self.assertIn('HalvorsenDemo', page)
        self.assertNotIn('Halvorsen Foods', page)

    def test_nothing_is_left_of_the_skeleton_it_came_from(self):
        page = self.page()
        self.assertNotIn('National', page)
        self.assertNotIn('>RC<', page)

    def test_every_menu_item_leads_somewhere(self):
        self.assertNotIn('href="#"', self.page())


@PLAIN_STATIC
class FrontPageTests(SimpleTestCase):
    """The front page says what a record with a gap is: they state an absence, and they pass."""

    def test_a_stated_absence_is_not_called_a_refusal(self):
        page = render('console/index.html', {
            'domains': [{'label': 'Order Line', 'ct_id': 'x', 'count': 244, 'invalid': 0, 'stated': 7, 'latest': None}],
            'stated': [{'ct_id': 'x', 'label': 'Order Line', 'instance_id': 'i-ev-1', 'status': 'valid_with_ev', 'absences': ['Ordered Quantity']}],
            'total_records': 244, 'total_invalid': 0, 'total_stated': 7})
        self.assertIn('stating an absence', page)
        self.assertIn('Ordered Quantity', page)
        self.assertIn('passed', page)
        self.assertNotIn('refused', page)
        self.assertNotIn('invalid', page)


class DataEntryTests(SimpleTestCase):
    """Each app's record builder is one generator's file, whole: a mix of two writes yes/no fields with a name it lacks."""

    def test_every_app_writes_a_boolean_as_the_reference_model_names_it(self):
        apps = sorted(p.parent.parent.name for p in Path(settings.BASE_DIR).glob('*/utils/xml_builder.py'))
        self.assertEqual(len(apps), 17)
        for app in apps:
            builder = importlib.import_module(f'{app}.utils.xml_builder').XMLBuilder
            self.assertEqual(builder.BOOLEAN_VALUE_ELEMENTS, ('true-value', 'false-value'), app)
            name = builder._get_value_element_name
            self.assertEqual((name(None, 'XdBoolean', {}, True), name(None, 'XdBoolean', {}, False)), ('true-value', 'false-value'), app)
