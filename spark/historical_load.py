"""One-time historical load with PySpark (local mode).

raw JSON pages (data/raw/historical/**) -> clean, flag, de-duplicate -> Parquet partitioned by year
(data/lake/prices_history/) + a load report (data/dq/historical_load.json).

The row rules come from mandi.dq.ROW_RULES (SQL text), and market keys from
mandi.normalise.market_key, so this job and the daily DAG apply identical logic.

Usage: python spark/historical_load.py [--raw DIR] [--out DIR]
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Spark workers must use this interpreter, not whatever `python3` is first on PATH.
os.environ.setdefault("PYSPARK_PYTHON", sys.executable)

from pyspark.sql import SparkSession, Window  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402

from mandi import config, dq  # noqa: E402
from mandi.normalise import canonical_district, canonical_state, market_key  # noqa: E402


def name_map(spark: SparkSession, raw_names):
    """Normalise each DISTINCT (state, district, market) spelling once in plain Python,
    then broadcast-join it back. There are only thousands of distinct names against
    millions of rows, so this is far cheaper than a Python UDF on every row."""
    distinct = raw_names.distinct().toPandas()
    distinct["state"] = distinct["raw_state"].map(canonical_state)
    distinct["district"] = distinct["raw_district"].map(canonical_district)
    distinct["market_key"] = distinct["market"].map(market_key)
    return spark.createDataFrame(distinct)


def build(spark: SparkSession, raw: Path):
    # Each page file is one JSON array of records. Read everything as strings first:
    # the API returns prices as text and sometimes as numbers.
    # recursiveFileLookup also turns off partition discovery, so folder names like
    # commodity=Onion don't become columns that clash with the record's own fields.
    df = (spark.read.option("multiLine", True).option("primitivesAsString", True)
          .option("recursiveFileLookup", True).option("pathGlobFilter", "offset=*.json*")
          .json(str(raw)))
    df = df.toDF(*[c.lower() for c in df.columns])

    price = lambda c: F.regexp_replace(F.col(c), ",", "").try_cast("double")  # noqa: E731  ("NA" -> null)
    raw_names = df.select(F.col("state").alias("raw_state"), F.col("district").alias("raw_district"),
                          F.trim("market").alias("market"))
    names = name_map(spark, raw_names)

    clean = df.select(
        F.coalesce(F.try_to_date("arrival_date", "dd/MM/yyyy"),
                   F.try_to_date("arrival_date", "yyyy-MM-dd")).alias("arrival_date"),
        F.col("state").alias("raw_state"),
        F.col("district").alias("raw_district"),
        F.trim("market").alias("market"),
        F.trim("commodity").alias("commodity"),
        F.coalesce(F.trim("variety"), F.lit("")).alias("variety"),
        F.coalesce(F.trim("grade"), F.lit("")).alias("grade"),
        price("min_price").alias("min_price"),
        price("max_price").alias("max_price"),
        price("modal_price").alias("modal_price"),
    )
    clean = (clean.join(F.broadcast(names), ["raw_state", "raw_district", "market"], "left")
             .drop("raw_state", "raw_district"))

    # Flag (don't drop) rows that break a validity rule; keep the rule name for debugging.
    flags = [F.when(F.expr(rule), F.lit(name)) for name, rule in dq.ROW_RULES.items()]
    clean = (clean
             .withColumn("dq_reasons", F.concat_ws(",", *flags))
             .withColumn("dq_bad", F.col("dq_reasons") != "")
             .withColumn("unparsed_date", F.col("arrival_date").isNull() | F.col("market_key").isNull()
                         | F.col("state").isNull() | F.col("commodity").isNull()))

    # Exact duplicates on the grain: keep one row (the API repeats rows across pages).
    w = Window.partitionBy(*dq.GRAIN).orderBy(F.col("modal_price").desc_nulls_last())
    ranked = clean.withColumn("_rn", F.row_number().over(w))
    return clean, ranked


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, default=config.RAW / "historical")
    ap.add_argument("--out", type=Path, default=config.LAKE / "prices_history")
    ap.add_argument("--report", type=Path, default=config.DQ_REPORTS / "historical_load.json")
    args = ap.parse_args()

    spark = (SparkSession.builder.master("local[*]").appName("mandi-historical-load")
             .config("spark.sql.session.timeZone", "Asia/Kolkata")
             .config("spark.driver.memory", "6g")
             .config("spark.ui.showConsoleProgress", "false").getOrCreate())
    spark.sparkContext.setLogLevel("WARN")

    clean, ranked = build(spark, args.raw)
    ranked.cache()
    report = {
        "rows_read": clean.count(),
        "rows_unparseable": ranked.filter("unparsed_date").count(),
        "duplicate_rows_dropped": ranked.filter("_rn > 1").count(),
        "rows_flagged_bad": ranked.filter("_rn = 1 AND dq_bad").count(),
        "flag_counts": {r["dq_reasons"]: r["count"] for r in
                        ranked.filter("_rn = 1 AND dq_bad").groupBy("dq_reasons").count().collect()},
        "market_spellings_merged": ranked.groupBy("state", "district", "market_key")
                                         .agg(F.countDistinct("market").alias("n"))
                                         .filter("n > 1").agg(F.sum(F.col("n") - 1)).collect()[0][0] or 0,
    }
    final = (ranked.filter("_rn = 1 AND NOT unparsed_date")
             .drop("_rn", "unparsed_date")
             .withColumn("year", F.year("arrival_date")))
    report["rows_written"] = final.count()
    report["date_min"] = str(final.agg(F.min("arrival_date")).collect()[0][0])
    report["date_max"] = str(final.agg(F.max("arrival_date")).collect()[0][0])
    final.repartition("year").write.mode("overwrite").partitionBy("year").parquet(str(args.out))

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    spark.stop()


if __name__ == "__main__":
    main()
