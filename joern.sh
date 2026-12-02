SRC=/Users/gleb/Projects/work/snowflake-jdbc
OUT=/Users/gleb/vul-benchmark/out

docker run --rm \
  -v "$SRC:/src:ro" \
  -v "$OUT:/out" \
  ghcr.io/joernio/joern:nightly \
  joern-parse /src --output /out/project.bin --language java