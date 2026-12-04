import unittest


class ArticleTest(unittest.TestCase):
    def test_article_parser_preserves_formula_text_and_ignores_scripts(self):
        from rengine.literature import Article
        parser = Article()
        parser.feed('<nav>menu</nav><article><p>Theorem</p><script>hidden</script>'
                    '<math alttext="x+y"></math></article>')
        self.assertEqual(parser.parts, ["Theorem", "x+y"])
