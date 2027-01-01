import csv
import io
import zipfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import TestCase
from django.urls import reverse

from .forms import BulkRevisionMaterialUploadForm
from .models import Class, Curriculum, RevisionMaterial, SchemeOfWork, Subject


class StaffResourceUploadTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username='resource-staff',
            password='test-password',
            is_staff=True,
        )
        self.user = get_user_model().objects.create_user(
            username='resource-user',
            password='test-password',
        )
        self.class_ref = Class.objects.create(
            name='Grade 6',
            curriculum='cbe',
            level='primary',
        )
        self.subject = Subject.objects.create(
            class_ref=self.class_ref,
            name='Science',
        )
        self.client.force_login(self.staff)

    def test_upload_dashboard_and_forms_are_staff_only(self):
        upload_url = reverse('staff_upload_resource', args=['resource'])
        self.client.logout()
        response = self.client.get(reverse('staff_resource_dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get(upload_url).status_code, 302)
        bulk_upload_url = reverse('staff_bulk_upload_resources')
        self.assertEqual(self.client.get(bulk_upload_url).status_code, 302)

        self.client.force_login(self.user)
        response = self.client.get(reverse('staff_resource_dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get(upload_url).status_code, 302)
        self.assertEqual(self.client.get(bulk_upload_url).status_code, 302)

    def test_dashboard_links_to_each_upload_category(self):
        response = self.client.get(reverse('staff_resource_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Upload Notes')
        self.assertContains(response, 'Upload Exams')
        self.assertContains(response, 'Upload CBC Books')
        self.assertContains(response, 'Upload Marking Schemes')
        self.assertContains(response, 'Upload Scheme of Work')
        self.assertContains(response, 'Bulk ZIP Upload')
        self.assertContains(response, reverse('admin:revision_class_add'))
        self.assertContains(response, reverse('admin:revision_class_changelist'))
        self.assertContains(response, reverse('admin:revision_subject_changelist'))

    def test_staff_can_upload_revision_material(self):
        response = self.client.post(
            reverse('staff_upload_resource', args=['resource']),
            {
                'title': 'Science Notes',
                'subject': self.subject.pk,
                'material_type': 'notes',
                'term': 'term1',
                'description': 'Grade 6 notes',
                'year': '2026',
                'is_free': 'on',
                'price': '0',
                'file': SimpleUploadedFile('science.txt', b'notes'),
            },
        )

        self.assertEqual(response.status_code, 302)
        material = RevisionMaterial.objects.get(title='Science Notes')
        self.assertEqual(material.material_type, 'notes')
        self.assertEqual(material.subject, self.subject)
        material.file.delete(save=False)

    def test_staff_can_upload_scheme_and_curriculum(self):
        scheme_response = self.client.post(
            reverse('staff_upload_resource', args=['scheme']),
            {
                'class_ref': self.class_ref.pk,
                'subject': self.subject.pk,
                'title': 'Grade 6 Science Term 1',
                'term': 'term1',
                'academic_year': '2026',
                'weeks_count': '12',
                'description': '',
                'is_active': 'on',
                'file': SimpleUploadedFile('science-scheme.docx', b'docx'),
            },
        )
        self.assertEqual(scheme_response.status_code, 302)
        self.assertEqual(scheme_response['Location'], reverse('staff_resource_dashboard'))
        scheme = SchemeOfWork.objects.get(title='Grade 6 Science Term 1')
        scheme.file.delete(save=False)

        with patch(
            'revision.views.extract_document_text',
            return_value='Science strand\nLiving things\nLearning outcomes',
        ), patch(
            'revision.views.render', return_value=HttpResponse('review')
        ) as render_template:
            curriculum_response = self.client.post(
                reverse('staff_upload_resource', args=['curriculum']),
                {
                    'class_ref': self.class_ref.pk,
                    'subject': self.subject.pk,
                    'curriculum_type': 'cbc',
                    'academic_year': '2026',
                    'extracted_topics': '',
                    'is_active': 'on',
                    'file': SimpleUploadedFile('science-curriculum.pdf', b'pdf'),
                },
            )
        self.assertEqual(curriculum_response.status_code, 200)
        self.assertIn('Science strand', render_template.call_args.args[2]['review_text'])
        self.assertEqual(
            render_template.call_args.args[2]['review_form'].initial['extracted_topics'],
            'Science strand\nLiving things\nLearning outcomes',
        )
        curriculum = Curriculum.objects.get(subject=self.subject)
        self.assertFalse(curriculum.is_active)
        self.assertEqual(curriculum.extracted_topics, '')

        with patch(
            'revision.views.render', return_value=HttpResponse('dashboard')
        ):
            review_response = self.client.post(
                reverse('staff_upload_resource', args=['curriculum']),
                {
                    'curriculum_review_action': 'confirm',
                    'extracted_topics': 'Living things\nLearning outcomes',
                    'activate': 'on',
                },
            )
        self.assertEqual(review_response.status_code, 302)
        self.assertEqual(review_response['Location'], reverse('staff_resource_dashboard'))
        curriculum.refresh_from_db()
        self.assertTrue(curriculum.is_active)
        self.assertEqual(curriculum.extracted_topics, 'Living things\nLearning outcomes')
        curriculum.file.delete(save=False)

    def test_curriculum_upload_requires_linked_subject_and_supported_file(self):
        other_class = Class.objects.create(
            name='Grade 7',
            curriculum='cbe',
            level='secondary',
        )
        other_subject = Subject.objects.create(
            class_ref=other_class,
            name='Agriculture',
        )
        response = self.client.post(
            reverse('staff_upload_resource', args=['curriculum']),
            {
                'class_ref': self.class_ref.pk,
                'subject': other_subject.pk,
                'curriculum_type': 'cbc',
                'academic_year': '2026',
                'file': SimpleUploadedFile('science-curriculum.pdf', b'pdf'),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Choose a subject linked to the selected class.')
        self.assertFalse(Curriculum.objects.filter(subject=other_subject).exists())

        response = self.client.post(
            reverse('staff_upload_resource', args=['curriculum']),
            {
                'class_ref': self.class_ref.pk,
                'subject': self.subject.pk,
                'curriculum_type': 'cbc',
                'academic_year': '2026',
                'file': SimpleUploadedFile('science-curriculum.exe', b'executable'),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Upload a PDF, DOCX, PPTX, XLSX, CSV, TXT')
        self.assertFalse(Curriculum.objects.filter(subject=self.subject).exists())

    @patch(
        'revision.views.extract_document_text',
        side_effect=ValueError('No readable text was found in the document.'),
    )
    def test_staff_cannot_activate_curriculum_without_readable_preview(self, extract_text):
        with patch(
            'revision.views.render', return_value=HttpResponse('review')
        ) as render_template:
            response = self.client.post(
                reverse('staff_upload_resource', args=['curriculum']),
                {
                    'class_ref': self.class_ref.pk,
                    'subject': self.subject.pk,
                    'curriculum_type': 'cbc',
                    'academic_year': '2026',
                    'extracted_topics': '',
                    'is_active': 'on',
                    'file': SimpleUploadedFile('science-curriculum.pdf', b'pdf'),
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn('No readable text', render_template.call_args.args[2]['review_error'])
        curriculum = Curriculum.objects.get(subject=self.subject)
        self.assertFalse(curriculum.is_active)

        with patch(
            'revision.views.render', return_value=HttpResponse('review')
        ) as render_template:
            review_response = self.client.post(
                reverse('staff_upload_resource', args=['curriculum']),
                {
                    'curriculum_review_action': 'confirm',
                    'extracted_topics': 'Living things',
                    'activate': 'on',
                },
            )

        self.assertEqual(review_response.status_code, 200)
        self.assertIn(
            'Upload a searchable document',
            str(render_template.call_args.args[2]['review_form'].errors),
        )
        curriculum.refresh_from_db()
        self.assertFalse(curriculum.is_active)
        curriculum.file.delete(save=False)

    def make_bulk_archive(self, rows, files):
        manifest = io.StringIO()
        writer = csv.DictWriter(
            manifest,
            fieldnames=(
                'filename',
                'title',
                'subject_id',
                'material_type',
                'term',
                'description',
                'year',
                'is_free',
                'price',
            ),
        )
        writer.writeheader()
        writer.writerows(rows)

        archive_buffer = io.BytesIO()
        with zipfile.ZipFile(archive_buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('manifest.csv', manifest.getvalue())
            for filename, content in files.items():
                archive.writestr(filename, content)
        return SimpleUploadedFile('resources.zip', archive_buffer.getvalue(), 'application/zip')

    def test_staff_can_bulk_upload_resources_from_manifest(self):
        uploaded_zip = self.make_bulk_archive(
            [
                {
                    'filename': 'files/science-notes.txt',
                    'title': 'Science Notes',
                    'subject_id': self.subject.pk,
                    'material_type': 'notes',
                    'term': 'term1',
                    'description': 'Revision notes',
                    'year': 2026,
                    'is_free': 'true',
                    'price': '0',
                },
                {
                    'filename': 'science-paper.txt',
                    'title': 'Science Paper',
                    'subject_id': self.subject.pk,
                    'material_type': 'past_paper',
                    'term': 'term2',
                    'description': '',
                    'year': 2025,
                    'is_free': 'false',
                    'price': '150',
                },
            ],
            {
                'files/science-notes.txt': b'notes content',
                'science-paper.txt': b'paper content',
            },
        )

        response = self.client.post(
            reverse('staff_bulk_upload_resources'),
            {'zip_file': uploaded_zip},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('staff_resource_dashboard'))
        self.assertEqual(RevisionMaterial.objects.count(), 2)
        notes = RevisionMaterial.objects.get(title='Science Notes')
        paper = RevisionMaterial.objects.get(title='Science Paper')
        self.assertEqual(notes.file.read(), b'notes content')
        self.assertEqual(paper.file.read(), b'paper content')
        self.assertTrue(notes.is_free)
        self.assertFalse(paper.is_free)
        self.assertEqual(paper.price, 150)
        notes.file.delete(save=False)
        paper.file.delete(save=False)

    def test_bulk_upload_rejects_manifest_references_to_missing_files(self):
        uploaded_zip = self.make_bulk_archive(
            [{
                'filename': 'missing.pdf',
                'title': 'Missing resource',
                'subject_id': self.subject.pk,
                'material_type': 'notes',
                'term': 'all',
                'description': '',
                'year': '',
                'is_free': 'true',
                'price': '0',
            }],
            {},
        )

        form = BulkRevisionMaterialUploadForm(files={'zip_file': uploaded_zip})

        self.assertFalse(form.is_valid())
        self.assertIn('missing or invalid filename', str(form.errors))
        self.assertEqual(RevisionMaterial.objects.count(), 0)


class RevisionLibrarySubjectGroupingTests(TestCase):
    def test_class_folder_shows_all_class_materials(self):
        school_class = Class.objects.create(
            name='Grade 8',
            curriculum='cbe',
            level='secondary',
        )
        science = Subject.objects.create(class_ref=school_class, name='Science')
        mathematics = Subject.objects.create(class_ref=school_class, name='Mathematics')
        RevisionMaterial.objects.create(
            subject=science,
            title='Science Notes',
            material_type='notes',
        )
        RevisionMaterial.objects.create(
            subject=mathematics,
            title='Mathematics Past Paper',
            material_type='past_paper',
        )

        dashboard = self.client.get(reverse('search_materials'))
        self.assertContains(dashboard, 'Browse by Class')
        self.assertContains(dashboard, f'?class={school_class.pk}')
        self.assertContains(dashboard, 'Open class folder')

        class_resources = self.client.get(
            reverse('search_materials'),
            {'class': school_class.pk},
        )
        self.assertEqual(class_resources.status_code, 200)
        self.assertContains(class_resources, 'Science Notes')
        self.assertContains(class_resources, 'Mathematics Past Paper')
        self.assertNotContains(class_resources, 'Open class folder')

    def test_materials_are_grouped_by_subject_and_sorted_within_groups(self):
        school_class = Class.objects.create(
            name='Form 2',
            curriculum='844',
            level='secondary',
        )
        biology = Subject.objects.create(class_ref=school_class, name='Biology')
        mathematics = Subject.objects.create(class_ref=school_class, name='Mathematics')
        RevisionMaterial.objects.create(subject=biology, title='Zebra Notes')
        RevisionMaterial.objects.create(subject=biology, title='Apple Notes')
        RevisionMaterial.objects.create(subject=mathematics, title='Algebra Notes')

        response = self.client.get(
            reverse('search_materials'),
            {'type': 'notes', 'sort': 'title'},
        )

        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        biology_section = content.index('<h4 id="subject-group-1">Biology</h4>')
        mathematics_section = content.index('<h4 id="subject-group-2">Mathematics</h4>')
        apple_notes = content.index('Apple Notes')
        zebra_notes = content.index('Zebra Notes')
        algebra_notes = content.index('Algebra Notes')
        self.assertLess(biology_section, mathematics_section)
        self.assertLess(biology_section, apple_notes)
        self.assertLess(apple_notes, zebra_notes)
        self.assertLess(zebra_notes, mathematics_section)
        self.assertLess(mathematics_section, algebra_notes)

    def test_subject_opens_notes_and_revision_folders(self):
        school_class = Class.objects.create(
            name='Form 3',
            curriculum='844',
            level='secondary',
        )
        subject = Subject.objects.create(class_ref=school_class, name='Chemistry')
        RevisionMaterial.objects.create(
            subject=subject,
            title='Chemistry Notes',
            material_type='notes',
        )
        RevisionMaterial.objects.create(
            subject=subject,
            title='Chemistry Past Paper',
            material_type='past_paper',
        )

        dashboard = self.client.get(reverse('search_materials'))
        self.assertContains(
            dashboard,
            reverse('subject_materials', args=[subject.pk]),
        )
        self.assertContains(dashboard, 'Open subject folders')
        self.assertNotContains(dashboard, 'Chemistry Notes')

        subject_url = reverse('subject_materials', args=[subject.pk])
        folders = self.client.get(subject_url)
        self.assertContains(folders, '?folder=notes')
        self.assertContains(folders, '?folder=revision')
        self.assertNotContains(folders, 'Chemistry Notes')

        notes = self.client.get(subject_url, {'folder': 'notes'})
        self.assertContains(notes, 'Chemistry Notes')
        self.assertNotContains(notes, 'Chemistry Past Paper')

        revision = self.client.get(subject_url, {'folder': 'revision'})
        self.assertContains(revision, 'Chemistry Past Paper')
        self.assertNotContains(revision, 'Chemistry Notes')
