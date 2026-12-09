from django.contrib.contenttypes.models import ContentType

from testapp.models import Article, Bookmark, Page
from testapp.test_write import WriteTestCase


class GenericReferenceTest(WriteTestCase):
    """A generic foreign key is one reference, to one of several types"""

    def setUp(self):
        super().setUp()
        self.article = Article.objects.create(title="News", language_code="de")
        self.bookmark = Bookmark.objects.create(
            title="Start",
            content_type=ContentType.objects.get_for_model(Page),
            object_id=str(self.home.pk),
        )
        self.path = f"resources/testapp.bookmark/{self.bookmark.pk}/"

    def test_read(self):
        data = self.get(self.path, expand="references").json()
        self.assertEqual(
            data["fields"],
            {"title": "Start", "target": {"type": "testapp.page", "id": self.home.pk}},
        )
        page = data["meta"]["references"]["testapp.page"][str(self.home.pk)]
        self.assertEqual(page["path"], "/de/")

        empty = Bookmark.objects.create(title="Leer")
        data = self.get(f"resources/testapp.bookmark/{empty.pk}/").json()
        self.assertIsNone(data["fields"]["target"])

    def test_schema(self):
        schema = self.get("schema/testapp.bookmark/").json()
        target = schema["properties"]["target"]
        self.assertEqual(target["type"], ["object", "null"])
        self.assertEqual(
            target["properties"]["type"]["enum"], ["testapp.article", "testapp.page"]
        )
        self.assertEqual(target["x-feincms3-ref"], ["testapp.article", "testapp.page"])

    def test_write(self):
        response = self.send(
            "post",
            "resources/testapp.bookmark/",
            {
                "fields": {
                    "title": "News",
                    "target": {"type": "testapp.article", "id": self.article.pk},
                }
            },
        )
        self.assertEqual(response.status_code, 201, response.json())
        bookmark = Bookmark.objects.get(pk=response.json()["id"])
        self.assertEqual(bookmark.target, self.article)

        response = self.send(
            "patch", self.path, {"fields": {"target": None}}, etag=self.etag(self.path)
        )
        self.assertEqual(response.status_code, 200, response.json())
        self.bookmark.refresh_from_db()
        self.assertIsNone(self.bookmark.content_type)
        self.assertEqual(self.bookmark.object_id, "")

    def test_round_trip(self):
        data = self.get(self.path).json()
        response = self.send(
            "patch", self.path, {"fields": data["fields"]}, etag=data["meta"]["etag"]
        )
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()["meta"]["etag"], data["meta"]["etag"])

    def test_errors(self):
        def errors(target):
            response = self.send(
                "patch",
                self.path,
                {"fields": {"target": target}},
                etag=self.etag(self.path),
            )
            self.assertEqual(response.status_code, 422)
            return response.json()["errors"]

        # Not one of the types the admin allows
        self.assertEqual(
            errors({"type": "testapp.person", "id": 1}),
            [
                {
                    "path": "fields.target",
                    "message": "Expected a reference to testapp.article, testapp.page.",
                }
            ],
        )
        self.assertEqual(errors(self.home.pk)[0]["path"], "fields.target")
        # The model's validation of the object id is the reference's too
        self.assertEqual(
            errors({"type": "testapp.page", "id": 999999}),
            [{"path": "fields.target", "message": "The target doesn't exist."}],
        )
