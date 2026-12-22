import sqlite3, sys

con = sqlite3.connect(r"D:\项目制作\UrbanBike-Analytics\data\urbanbike.db")
print("indexes:", con.execute("select name from sqlite_master where type='index' and tbl_name='trips'").fetchall())
for t in ("trips", "stations", "hourly_demand", "daily_demand", "monthly_statistics"):
    print(t, con.execute(f"select count(*) from {t}").fetchone()[0])
print("sum(monthly.total_trips):", con.execute("select sum(total_trips) from monthly_statistics").fetchone()[0])
print("months:", con.execute("select count(*) from monthly_statistics").fetchone()[0])
