{# 現存植生図2024 のポリゴン。pipelines/vegetation.py が GeoPackage ごとに書いた Parquet をそのまま読む（形は WKB、属性は原典の名前と文字列のまま）。
   filename は読んだ Parquet の置き場所で、名前が GeoPackage の名前（拡張子を除く）と同じ。 #}

select * from read_parquet('data/vegetation/polygon/*.parquet', filename = true)
