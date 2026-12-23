"""Regression: recover from an empty runtime catalog without changing existing data."""
from django.test import override_settings
from django.conf import settings
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
from .models import Book, Message, Gift, Illustration, Wishlist, ReadingLog
from .tests import FlowTestCase

@override_settings(SANTA_MODE="demo")
class GiftCatalogRecoveryTests(FlowTestCase):
    def prepared(self):
        entry = self.create_log().json()
        url = f'/api/logs/{entry["id"]}/'
        response = self.client.post(url + "illustration/", {}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["illustration"]["status"], "done")
        return entry, url

    def test_empty_catalog_recovers_on_first_gift(self):
        entry, url = self.prepared()
        drawing = Illustration.objects.get(reading_log_id=entry["id"])
        before = (drawing.image.name, drawing.santa_polygon, drawing.revision)
        Book.objects.all().delete()
        Message.objects.all().delete()
        response = self.open_gift(url)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Book.objects.count(), 100)
        self.assertEqual(Message.objects.count(), 80)
        self.assertEqual(self.open_gift(url).json(), response.json())
        self.assertEqual(Gift.objects.count(), 1)
        drawing.refresh_from_db()
        self.assertEqual((drawing.image.name, drawing.santa_polygon, drawing.revision), before)
        self.assertEqual(ReadingLog.objects.count(), 1)
        self.assertEqual(self.client.get(url + "image/").status_code, 200)

    def test_only_missing_messages_restore_existing_book_fields_and_wishlist(self):
        entry, url = self.prepared()
        book = Book.objects.first()
        book.description = "custom description"
        book.page_count = 321
        book.save()
        Wishlist.objects.create(user=ReadingLog.objects.get(pk=entry["id"]).user, book=book)
        Message.objects.all().delete()
        response = self.open_gift(url)
        self.assertEqual(response.status_code, 200, response.content)
        book.refresh_from_db()
        self.assertEqual(book.description, "custom description")
        self.assertEqual(book.page_count, 321)
        self.assertEqual(Book.objects.count(), 100)
        self.assertEqual(Message.objects.count(), 80)
        self.assertTrue(Wishlist.objects.filter(book=book).exists())

    def test_redraw_restores_alternatives_without_deleting_old_gift(self):
        entry, url = self.prepared()
        first = self.open_gift(url).json()
        gift = Gift.objects.get(reading_log_id=entry["id"])
        old_book = gift.book
        old_pk = gift.pk
        Book.objects.exclude(pk=old_book.pk).delete()
        response = self.client.post(url + "gift/redraw/", {"revision": gift.revision}, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        gift.refresh_from_db()
        self.assertEqual(gift.pk, old_pk)
        self.assertNotEqual(gift.book_id, old_book.pk)
        self.assertTrue(Book.objects.filter(pk=old_book.pk).exists())
        self.assertEqual(Book.objects.count(), 100)
        self.assertEqual(Message.objects.count(), 80)

    def test_no_recovery_when_click_invalid(self):
        entry, url = self.prepared()
        Book.objects.all().delete()
        Message.objects.all().delete()
        self.assertEqual(self.open_gift(url, x=0.23, y=0.5).status_code, 409)
        self.assertEqual(Book.objects.count(), 0)
        self.assertEqual(Message.objects.count(), 0)

    def test_bad_catalog_does_not_partially_write(self):
        entry, url = self.prepared()
        Book.objects.all().delete()
        Message.objects.all().delete()
        with TemporaryDirectory() as tmp:
            (Path(tmp) / "catalog.json").write_text('{"books":[{"title":"incomplete"}],"messages":["test"]}')
            with self.settings(SHARED_DIR=Path(tmp)):
                response = self.open_gift(url)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(Book.objects.count(), 0)
        self.assertEqual(Message.objects.count(), 0)
        self.assertFalse(Gift.objects.exists())
