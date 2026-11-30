import unittest

from sync.enrich import (classify_level, classify_track, detect_country, extract_salary, india_ok, min_years,
                         remote_scope, work_mode)
from sync.sources import headline_amount_round, headline_company


class Track(unittest.TestCase):
    def test_founders_office_beats_analyst(self):
        self.assertEqual(classify_track("Analyst - Founder's Office"), "Founder's Office & Strategy")
        self.assertEqual(classify_track("Chief of Staff to the CEO"), "Founder's Office & Strategy")
        self.assertEqual(classify_track("Deployment Strategist I (DS-1)"), "Founder's Office & Strategy")

    def test_common_tracks(self):
        self.assertEqual(classify_track("Senior Backend Engineer"), "Engineering")
        self.assertEqual(classify_track("ML Research Engineer"), "AI & ML")
        self.assertEqual(classify_track("GTM Associate"), "Sales & GTM")
        self.assertEqual(classify_track("Growth Marketing Manager"), "Marketing & Growth")
        self.assertEqual(classify_track("Underwater Basket Weaver"), "Other")


class Level(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(classify_level("Software Engineering Intern"), "Intern")
        self.assertEqual(classify_level("Chief of Staff"), "Mid")  # not an exec title
        self.assertEqual(classify_level("Head of Growth"), "Lead")
        self.assertEqual(classify_level("Senior Product Designer"), "Senior")
        self.assertEqual(classify_level("Associate, Business Operations"), "Entry")
        self.assertEqual(classify_level("Deployment Strategist I"), "Entry")
        self.assertEqual(classify_level("Assistant Program Manager"), "Mid")
        self.assertEqual(classify_level("Senior Marketing Manager"), "Senior")
        self.assertEqual(classify_level("Product Marketing Manager"), "Mid")


class Years(unittest.TestCase):
    def test_min_years(self):
        self.assertEqual(min_years("You have 2-3 years of experience in B2B sales."), 2)
        self.assertEqual(min_years("5+ years experience building systems; 3 years with Go"), 3)
        self.assertEqual(min_years("Experience: 4 to 8 years"), 4)
        self.assertIsNone(min_years("We were founded 10 years ago."))
        self.assertIsNone(min_years("No experience requirement mentioned."))


class Geo(unittest.TestCase):
    def test_singapore_role_is_not_anywhere(self):
        # The original radar tagged this "Worldwide / Anywhere".
        cc = detect_country("Singapore")
        mode = work_mode("Singapore")
        self.assertEqual((cc, mode), ("SG", "On-site"))
        self.assertFalse(india_ok(cc, mode, remote_scope("Singapore", mode, cc)))

    def test_remote_us_only(self):
        loc = "Remote (US)"
        cc, mode = detect_country(loc), work_mode(loc)
        scope = remote_scope(loc, mode, cc)
        self.assertEqual((cc, mode, scope), ("US", "Remote", "US"))
        self.assertFalse(india_ok(cc, mode, scope))

    def test_india_and_global(self):
        self.assertTrue(india_ok(detect_country("Bengaluru, Karnataka"), "On-site", ""))
        loc = "Remote, Global"
        self.assertEqual(remote_scope(loc, work_mode(loc), detect_country(loc)), "Global")
        self.assertTrue(india_ok("", "Remote", "Global"))
        self.assertEqual(detect_country("Austin, TX"), "US")
        self.assertEqual(detect_country("", "India"), "IN")
        self.assertEqual(work_mode("Bengaluru", workplace="Hybrid"), "Hybrid")


class Salary(unittest.TestCase):
    def test_salary(self):
        self.assertEqual(extract_salary("Base pay $120,000 - $150,000 plus equity"), "$120k-$150k")
        self.assertEqual(extract_salary("CTC: 12-18 LPA"), "₹12-18 LPA")
        self.assertEqual(extract_salary("Grew revenue $5 to $10 last year"), "")
        self.assertEqual(extract_salary("", "$164K – $225K"), "$164K - $225K")


class Funding(unittest.TestCase):
    def test_headline_company(self):
        self.assertEqual(headline_company("YC-backed Signatur Biosciences raises $5M to bring tests"), "Signatur Biosciences")
        self.assertEqual(headline_company("UK’s BugBiome bags €3M to replace pesticides"), "BugBiome")
        self.assertEqual(headline_company("Brazilian startup Zippy raises $490K to improve child safety"), "Zippy")
        self.assertEqual(headline_company("Nvidia and AMD back quantum startup Riverlane in $140m Series D"), "")
        self.assertEqual(headline_company("Vuon, Founded by Stripe Alums, Raises $10M So AI Agents Work"), "Vuon")

    def test_amount_round(self):
        self.assertEqual(headline_amount_round("Acme raises $12.5 million Series A"), ("$12.5M", "Series A"))
        self.assertEqual(headline_amount_round("Foo bags Rs 40 Cr in pre-Series A round"), ("₹40 Cr", "Pre-Series A"))


if __name__ == "__main__":
    unittest.main()
