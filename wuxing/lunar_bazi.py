# wuxing/lunar_bazi.py
"""八字排盘引擎（按 6tail/lunar-python 的 EightChar / Yun / DaYun / XiaoYun / LiuNian / LiuYue 重写）。

纯标准库，无第三方依赖。对外提供：
    bazi = LunarBazi(aware_datetime, sect=2)
    bazi.getYear() / getMonth() / getDay() / getTime()
    bazi.getYearShiShenGan() ... 等全部 EightChar 接口
    bazi.getYun(gender, sect=1) -> Yun

另外提供 build_chart(...)，返回与 wuxing.paipan.Chart 兼容的对象，
供 ui.py 直接使用（字段名保持一致，并附带新增字段）。

口径说明（与 lunar-python 一致）：
  - 年柱：立春交接（精确到秒）
  - 月柱：十二节交接（精确到秒）
  - 日柱：sect=2（默认）晚子时算当天；sect=1 晚子时算次日
  - 时柱：时支按 23:00 起子；时干按"晚子时算次日"的日干起
  - 大运：sect=1 按天数和时辰数（3天1年、1天4个月、1时辰10天）；
          sect=2 按分钟数（4320分钟1年）
"""

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .calendar import (
    branch_for_hour,
    day_ganzhi,
    find_longitude_time,
    month_info,
    solar_longitude,
    year_ganzhi_and_start,
)
from .rules import (
    ELEMENT,
    GAN,
    HIDDEN,
    ZHI,
    ganzhi,
    hour_gan,
    na_yin,
    pair_index,
    ten_god,
)

UTC = timezone.utc

MONTH_ZHI = ("", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥", "子", "丑")
CHANG_SHENG = (
    "长生", "沐浴", "冠带", "临官", "帝旺", "衰",
    "病", "死", "墓", "绝", "胎", "养",
)
CHANG_SHENG_OFFSET = {
    "甲": 1, "丙": 10, "戊": 10, "庚": 7, "壬": 4,
    "乙": 6, "丁": 9, "己": 9, "辛": 0, "癸": 3,
}
HE_GAN_5 = ["己", "庚", "辛", "壬", "癸", "甲", "乙", "丙", "丁", "戊"]
HE_ZHI_6 = ["丑", "子", "亥", "戌", "酉", "申", "未", "午", "巳", "辰", "卯", "寅"]

# 十二节（太阳黄经）与名称
JIE_NAMES = (
    "立春", "惊蛰", "清明", "立夏", "芒种", "小暑",
    "立秋", "白露", "寒露", "立冬", "大雪", "小寒",
)


def _as_utc(dt):
    if dt.tzinfo is None or dt.utcoffset() is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _resolve_tz(timezone_info):
    if isinstance(timezone_info, str):
        name = timezone_info.strip()
        if not name:
            raise ValueError("时区名称不能为空")
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise ValueError("无法识别时区：" + name) from exc
    if timezone_info is None:
        raise ValueError("缺少时区信息")
    if not hasattr(timezone_info, "utcoffset"):
        raise TypeError("timezone_info 必须是时区名称或时区对象")
    return timezone_info


# ------------------------------------------------------------
# 节气（十二节）定位
# ------------------------------------------------------------
def _jie_target(index):
    """第 index 个节对应的太阳黄经（立春=315°，每 30° 一个节）。"""
    return (315.0 + index * 30.0) % 360.0


def _jie_index_of(dt):
    """返回当前时刻所处"节"的序号（0=立春 … 11=小寒）。"""
    lon = solar_longitude(_as_utc(dt)) % 360.0
    phase = (lon - 315.0) % 360.0
    return int(math.floor(phase / 30.0)) % 12


def get_prev_jie(dt):
    """上一个"节"的交接时刻（UTC aware）。"""
    index = _jie_index_of(dt)
    target = _jie_target(index)
    found = find_longitude_time(_as_utc(dt), target, direction=-1, max_days=40)
    return found


def get_next_jie(dt):
    """下一个"节"的交接时刻（UTC aware）。"""
    index = (_jie_index_of(dt) + 1) % 12
    target = _jie_target(index)
    found = find_longitude_time(_as_utc(dt), target, direction=1, max_days=40)
    return found


# ------------------------------------------------------------
# 基础工具
# ------------------------------------------------------------
def _xun(gz):
    """干支所在旬（如 甲子）。"""
    try:
        index = pair_index(gz)
    except Exception:
        return ""
    start = index - index % 10
    return GAN[start % 10] + ZHI[start % 12]


def _xun_kong(gz):
    """干支的旬空（两个地支）。"""
    try:
        index = pair_index(gz)
    except Exception:
        return ""
    start = index - index % 10
    return ZHI[(start + 10) % 12] + ZHI[(start + 11) % 12]


def _di_shi(day_gan, day_gan_index, zhi_index):
    """日干在某地支的十二长生（地势）。"""
    offset = CHANG_SHENG_OFFSET.get(day_gan)
    if offset is None:
        return ""
    index = offset + (zhi_index if day_gan_index % 2 == 0 else -zhi_index)
    index %= 12
    return CHANG_SHENG[index]


def _time_zhi_index(dt):
    """时辰序号（子=0 … 亥=11）。23 点算子时。"""
    hour = dt.hour
    if hour == 23:
        return 0
    return int((hour + 1) // 2) % 12


def _add_years(dt, years):
    if not years:
        return dt
    year = dt.year + int(years)
    day = dt.day
    while day > 28:
        try:
            return dt.replace(year=year, day=day)
        except ValueError:
            day -= 1
    return dt.replace(year=year)


def _add_months(dt, months):
    if not months:
        return dt
    total = dt.year * 12 + (dt.month - 1) + int(months)
    year = total // 12
    month = total % 12 + 1
    day = dt.day
    while day > 28:
        try:
            return dt.replace(year=year, month=month, day=day)
        except ValueError:
            day -= 1
    return dt.replace(year=year, month=month)


# ------------------------------------------------------------
# 四柱
# ------------------------------------------------------------
@dataclass
class Pillar:
    name: str
    ganzhi: str
    gan: str
    zhi: str
    hidden: list
    ten_god_gan: str
    na_yin: str
    wu_xing: str = ""
    di_shi: str = ""
    xun: str = ""
    xun_kong: str = ""
    shi_shen_zhi: list = field(default_factory=list)


class LunarBazi:
    """八字（对应 lunar-python 的 EightChar）。"""

    def __init__(self, birth, timezone_info="Asia/Shanghai", sect=2,
                 hour_override=None):
        """birth：出生地当地钟表时间（naive datetime 或带时区）。"""
        if not isinstance(birth, datetime):
            raise TypeError("birth 必须是 datetime")
        if sect not in (1, 2):
            raise ValueError("sect 只能是 1 或 2")
        self.sect = sect
        zone = _resolve_tz(timezone_info)
        if birth.tzinfo is None:
            aware = birth.replace(tzinfo=zone, fold=0)
        else:
            aware = birth.astimezone(zone)
        self.birth = aware.replace(tzinfo=None)
        self.aware = aware
        self.utc = aware.astimezone(UTC)

        # 年柱
        self._year_gz, self._li_chun = year_ganzhi_and_start(aware)
        # 月柱
        m_gan, m_zhi, self._solar_lon = month_info(aware, self._year_gz[0])
        self._month_gz = m_gan + m_zhi
        # 日柱（两种口径）
        plain = self.birth
        self._day_gz_plain = day_ganzhi(plain)  # 子初换日（=晚子时算次日）
        # 晚子时算当天：把 23 点回退到当天
        if plain.hour == 23:
            same_day = plain - timedelta(hours=1)
            self._day_gz_same = day_ganzhi(same_day)
        else:
            self._day_gz_same = self._day_gz_plain
        # 时柱：时支按 hour_override（真太阳时）或钟表时间
        source = hour_override if hour_override is not None else plain
        self._time_zhi = branch_for_hour(source.hour, source.minute)
        self._time_gz = hour_gan(self._day_gz_plain[0], self._time_zhi) + self._time_zhi
        self._time_index = ZHI.index(self._time_zhi)

    # ---------------- 年柱 ----------------
    def getYear(self):
        return self._year_gz

    def getYearGan(self):
        return self._year_gz[0]

    def getYearZhi(self):
        return self._year_gz[1]

    def getYearGanIndex(self):
        return GAN.index(self.getYearGan())

    def getYearZhiIndex(self):
        return ZHI.index(self.getYearZhi())

    def getYearHideGan(self):
        return list(HIDDEN.get(self.getYearZhi(), []))

    def getYearNaYin(self):
        return na_yin(self.getYear())

    def getYearWuXing(self):
        return ELEMENT[self.getYearGan()] + ELEMENT[self.getYearZhi()]

    def getYearShiShenGan(self):
        return ten_god(self.getDayGan(), self.getYearGan())

    def getYearShiShenZhi(self):
        return [ten_god(self.getDayGan(), g) for g in self.getYearHideGan()]

    def getYearDiShi(self):
        return _di_shi(self.getDayGan(), self.getDayGanIndex(), self.getYearZhiIndex())

    def getYearXun(self):
        return _xun(self.getYear())

    def getYearXunKong(self):
        return _xun_kong(self.getYear())

    # ---------------- 月柱 ----------------
    def getMonth(self):
        return self._month_gz

    def getMonthGan(self):
        return self._month_gz[0]

    def getMonthZhi(self):
        return self._month_gz[1]

    def getMonthGanIndex(self):
        return GAN.index(self.getMonthGan())

    def getMonthZhiIndex(self):
        return ZHI.index(self.getMonthZhi())

    def getMonthHideGan(self):
        return list(HIDDEN.get(self.getMonthZhi(), []))

    def getMonthNaYin(self):
        return na_yin(self.getMonth())

    def getMonthWuXing(self):
        return ELEMENT[self.getMonthGan()] + ELEMENT[self.getMonthZhi()]

    def getMonthShiShenGan(self):
        return ten_god(self.getDayGan(), self.getMonthGan())

    def getMonthShiShenZhi(self):
        return [ten_god(self.getDayGan(), g) for g in self.getMonthHideGan()]

    def getMonthDiShi(self):
        return _di_shi(self.getDayGan(), self.getDayGanIndex(), self.getMonthZhiIndex())

    def getMonthXun(self):
        return _xun(self.getMonth())

    def getMonthXunKong(self):
        return _xun_kong(self.getMonth())

    # ---------------- 日柱 ----------------
    def getDay(self):
        return self._day_gz_same if self.sect == 2 else self._day_gz_plain

    def getDayGan(self):
        return self.getDay()[0]

    def getDayZhi(self):
        return self.getDay()[1]

    def getDayGanIndex(self):
        return GAN.index(self.getDayGan())

    def getDayZhiIndex(self):
        return ZHI.index(self.getDayZhi())

    def getDayHideGan(self):
        return list(HIDDEN.get(self.getDayZhi(), []))

    def getDayNaYin(self):
        return na_yin(self.getDay())

    def getDayWuXing(self):
        return ELEMENT[self.getDayGan()] + ELEMENT[self.getDayZhi()]

    def getDayShiShenGan(self):
        return "日主"

    def getDayShiShenZhi(self):
        return [ten_god(self.getDayGan(), g) for g in self.getDayHideGan()]

    def getDayDiShi(self):
        return _di_shi(self.getDayGan(), self.getDayGanIndex(), self.getDayZhiIndex())

    def getDayXun(self):
        return _xun(self.getDay())

    def getDayXunKong(self):
        return _xun_kong(self.getDay())

    # ---------------- 时柱 ----------------
    def getTime(self):
        return self._time_gz

    def getTimeGan(self):
        return self._time_gz[0]

    def getTimeZhi(self):
        return self._time_gz[1]

    def getTimeZhiIndex(self):
        return self._time_index

    def getTimeHideGan(self):
        return list(HIDDEN.get(self.getTimeZhi(), []))

    def getTimeNaYin(self):
        return na_yin(self.getTime())

    def getTimeWuXing(self):
        return ELEMENT[self.getTimeGan()] + ELEMENT[self.getTimeZhi()]

    def getTimeShiShenGan(self):
        return ten_god(self.getDayGan(), self.getTimeGan())

    def getTimeShiShenZhi(self):
        return [ten_god(self.getDayGan(), g) for g in self.getTimeHideGan()]

    def getTimeDiShi(self):
        return _di_shi(self.getDayGan(), self.getDayGanIndex(), self.getTimeZhiIndex())

    def getTimeXun(self):
        return _xun(self.getTime())

    def getTimeXunKong(self):
        return _xun_kong(self.getTime())

    # ---------------- 胎元 / 胎息 / 命宫 / 身宫 ----------------
    def getTaiYuan(self):
        gan = GAN[(self.getMonthGanIndex() + 1) % 10]
        zhi = ZHI[(self.getMonthZhiIndex() + 3) % 12]
        return gan + zhi

    def getTaiYuanNaYin(self):
        return na_yin(self.getTaiYuan())

    def getTaiXi(self):
        return HE_GAN_5[self.getDayGanIndex()] + HE_ZHI_6[self.getDayZhiIndex()]

    def getTaiXiNaYin(self):
        return na_yin(self.getTaiXi())

    def getMingGong(self):
        try:
            month_index = MONTH_ZHI.index(self.getMonthZhi())
            time_index = MONTH_ZHI.index(self.getTimeZhi())
        except ValueError:
            return ""
        offset = month_index + time_index
        offset = 26 - offset if offset >= 14 else 14 - offset
        gan_index = (self.getYearGanIndex() + 1) * 2 + offset
        while gan_index > 10:
            gan_index -= 10
        return GAN[gan_index - 1] + MONTH_ZHI[offset]

    def getMingGongNaYin(self):
        return na_yin(self.getMingGong())

    def getShenGong(self):
        try:
            month_index = MONTH_ZHI.index(self.getMonthZhi())
            time_index = ZHI.index(self.getTimeZhi()) + 1
        except ValueError:
            return ""
        offset = month_index + time_index
        if offset > 12:
            offset -= 12
        gan_index = (self.getYearGanIndex() + 1) * 2 + offset
        while gan_index > 10:
            gan_index -= 10
        return GAN[gan_index - 1] + MONTH_ZHI[offset]

    def getShenGongNaYin(self):
        return na_yin(self.getShenGong())

    # ---------------- 四柱汇总 ----------------
    def pillars(self):
        day_gan = self.getDayGan()
        day_index = self.getDayGanIndex()
        result = []
        for name, gz in (
            ("年柱", self.getYear()),
            ("月柱", self.getMonth()),
            ("日柱", self.getDay()),
            ("时柱", self.getTime()),
        ):
            zhi = gz[1]
            result.append(
                Pillar(
                    name=name,
                    ganzhi=gz,
                    gan=gz[0],
                    zhi=zhi,
                    hidden=list(HIDDEN.get(zhi, [])),
                    ten_god_gan="日主" if name == "日柱" else ten_god(day_gan, gz[0]),
                    na_yin=na_yin(gz),
                    wu_xing=ELEMENT[gz[0]] + ELEMENT[zhi],
                    di_shi=_di_shi(day_gan, day_index, ZHI.index(zhi)),
                    xun=_xun(gz),
                    xun_kong=_xun_kong(gz),
                    shi_shen_zhi=[ten_god(day_gan, g) for g in HIDDEN.get(zhi, [])],
                )
            )
        return result

    def toString(self):
        return self.getYear() + " " + self.getMonth() + " " + self.getDay() + " " + self.getTime()

    def __str__(self):
        return self.toString()

    # ---------------- 运 ----------------
    def getYun(self, gender, sect=1):
        return Yun(self, gender, sect)

    # ---------------- 节气 ----------------
    def getPrevJie(self):
        return get_prev_jie(self.utc)

    def getNextJie(self):
        return get_next_jie(self.utc)


# ------------------------------------------------------------
# 节气（按“日”取，与 小双排盘 dayunCal 一致）
# index: 1=小寒 2=大寒 3=立春 … 23=大雪 24=冬至
# ------------------------------------------------------------
def get_term_datetime(year, index):
    """返回某年第 index 个节气的 UTC 时刻。index 从 1 开始（1=小寒）。"""
    target = (285.0 + (index - 1) * 15.0) % 360.0
    start = datetime(year, 1, 1, tzinfo=UTC)
    return find_longitude_time(start, target, direction=1, max_days=370)


def get_term_local(year, index, zone=None):
    dt = get_term_datetime(year, index)
    if dt is None:
        return None
    if zone is None:
        zone = ZoneInfo("Asia/Shanghai")
    return dt.astimezone(zone)


def get_term_day(year, index, zone=None):
    local = get_term_local(year, index, zone)
    return local.day if local else 0


def get_term_hour(year, index, zone=None):
    local = get_term_local(year, index, zone)
    return local.hour if local else 0


def _date_diff(a, b):
    """(年,月,日) 相减，返回 a - b 的天数。"""
    da = datetime(a[0], a[1], a[2])
    db = datetime(b[0], b[1], b[2])
    return (da - db).days


MONTH_ZHI_ORDER = ("寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥", "子", "丑")


def jie_by_month_index(year, n):
    """月支序号 n（寅=0 … 丑=11）对应的“节”时刻（UTC）。"""
    target = (315.0 + (n % 12) * 30.0) % 360.0
    start_year = year + 1 if n == 11 else year
    start = datetime(start_year, 1, 1, tzinfo=UTC)
    return find_longitude_time(start, target, direction=1, max_days=370)


def jie_by_month_index_next(year, n):
    """下一个“节”时刻（UTC）。"""
    if n >= 11:
        return jie_by_month_index(year + 1, 0)
    return jie_by_month_index(year, n + 1)


def build_shun(year_gan, gender_flag):
    """gender_flag：0=男 1=女。返回 1=顺排 0=逆排（同 dayunCal.buildShun）。"""
    yang = year_gan in ("甲", "丙", "戊", "庚", "壬")
    if yang:
        return 1 if gender_flag == 0 else 0
    return 0 if gender_flag == 0 else 1


def cal_days(year, month, day, hour, forward, zone=None):
    """出生日到本节令的天数（同 dayunCal.calDays）。"""
    if month == 1:
        d = (year - 1, 12, get_term_day(year - 1, 23, zone))
    else:
        d = (year, month - 1, get_term_day(year, 2 * month - 3, zone))

    i_day = get_term_day(year, 2 * month - 1, zone)

    if month == 12:
        s = (year + 1, 1, get_term_day(year + 1, 1, zone))
    else:
        s = (year, month + 1, get_term_day(year, 2 * month + 1, zone))

    if forward:
        if day < i_day:
            g = i_day - day
        elif day == i_day:
            jie_hour = get_term_hour(year, 2 * month - 1, zone)
            g = (i_day - day) if hour < jie_hour else _date_diff(s, (year, month, day))
        else:
            g = _date_diff(s, (year, month, day))
    else:
        if day > i_day:
            g = day - i_day
        elif day == i_day:
            jie_hour = get_term_hour(year, 2 * month - 1, zone)
            g = (day - i_day) if hour > jie_hour else _date_diff((year, month, day), d)
        else:
            g = _date_diff((year, month, day), d)
    return g


def cal_yun_start(year, month, day, hour, year_gan, gender_flag, zone=None):
    """起运（起运年, 起运月, 天数）——同 dayunCal.calYunStart。"""
    forward = build_shun(year_gan, gender_flag) == 1
    u = int(round(cal_days(year, month, day, hour, forward, zone)))
    i = int(u / 3)
    l = int(u % 3 * 4)
    if i >= 10:
        l = 0
    d = year + i
    y = month + l
    if y > 12:
        d += 1
        y -= 12
    return d, y, u


# ------------------------------------------------------------
# 运
# ------------------------------------------------------------
class Yun:
    def __init__(self, eight_char, gender, sect=1):
        self._bazi = eight_char
        self._gender = gender  # 1男 0女
        self._sect = sect
        self._forward = build_shun(eight_char.getYearGan(), 0 if gender == 1 else 1) == 1
        zone = eight_char.aware.tzinfo
        d, y, u = cal_yun_start(
            eight_char.birth.year,
            eight_char.birth.month,
            eight_char.birth.day,
            eight_char.birth.hour,
            eight_char.getYearGan(),
            0 if gender == 1 else 1,
            zone,
        )
        self._start_solar_year = d
        self._start_solar_month = y
        self._start_days = u
        self._start_year = d - eight_char.birth.year
        self._start_month = y - eight_char.birth.month
        if self._start_month < 0:
            self._start_month += 12
        self._start_day = 0
        self._start_hour = 0

    def isForward(self):
        return self._forward

    def getStartYear(self):
        return self._start_year

    def getStartMonth(self):
        return self._start_month

    def getStartDay(self):
        return self._start_day

    def getStartHour(self):
        return self._start_hour

    def getStartDays(self):
        return self._start_days

    def getStartSolarYear(self):
        return self._start_solar_year

    def getStartSolarMonth(self):
        return self._start_solar_month

    def getStartSolar(self):
        return datetime(self._start_solar_year, self._start_solar_month, 1)

    def getDaYun(self, n=10):
        return [DaYun(self, i) for i in range(n)]

    def getBazi(self):
        return self._bazi


class DaYun:
    def __init__(self, yun, index):
        self._yun = yun
        self._bazi = yun.getBazi()
        self._index = index
        birth_year = self._bazi.birth.year
        start_year = yun.getStartSolar().year
        if index < 1:
            self._start_year = birth_year
            self._start_age = 1
            self._end_year = start_year - 1
            self._end_age = self._end_year - birth_year + 1
        else:
            add = (index - 1) * 10
            self._start_year = start_year + add
            self._start_age = self._start_year - birth_year + 1
            self._end_year = self._start_year + 9
            self._end_age = self._start_age + 9

    def getIndex(self):
        return self._index

    def getStartYear(self):
        return self._start_year

    def getEndYear(self):
        return self._end_year

    def getStartAge(self):
        return self._start_age

    def getEndAge(self):
        return self._end_age

    def getGanZhi(self):
        if self._index < 1:
            return ""
        offset = pair_index(self._bazi.getMonth())
        offset += self._index if self._yun.isForward() else -self._index
        return ganzhi(offset)

    def getXun(self):
        return _xun(self.getGanZhi())

    def getXunKong(self):
        return _xun_kong(self.getGanZhi())

    def getLiuNian(self, n=10):
        if self._index < 1:
            n = self._end_year - self._start_year + 1
        return [LiuNian(self, i) for i in range(max(0, n))]

    def getXiaoYun(self, n=10):
        if self._index < 1:
            n = self._end_year - self._start_year + 1
        return [XiaoYun(self, i, self._yun.isForward()) for i in range(max(0, n))]


class LiuNian:
    def __init__(self, da_yun, index):
        self._da_yun = da_yun
        self._bazi = da_yun._bazi
        self._index = index
        self._year = da_yun.getStartYear() + index
        self._age = da_yun.getStartAge() + index

    def getYear(self):
        return self._year

    def getAge(self):
        return self._age

    def getGanZhi(self):
        # 出生年（立春口径）的干支
        base = self._bazi.getYear()
        offset = pair_index(base) + self._index
        if self._da_yun.getIndex() > 0:
            offset += self._da_yun.getStartAge() - 1
        return ganzhi(offset)

    def getXun(self):
        return _xun(self.getGanZhi())

    def getXunKong(self):
        return _xun_kong(self.getGanZhi())

    def getLiuYue(self):
        return [LiuYue(self, i) for i in range(12)]


class LiuYue:
    def __init__(self, liu_nian, index):
        self._liu_nian = liu_nian
        self._index = index

    def getMonthInChinese(self):
        names = ("正", "二", "三", "四", "五", "六", "七", "八", "九", "十", "冬", "腊")
        return names[self._index] + "月"

    def getGanZhi(self):
        year_gan = self._liu_nian.getGanZhi()[0]
        offset = 0
        if year_gan in ("甲", "己"):
            offset = 2
        elif year_gan in ("乙", "庚"):
            offset = 4
        elif year_gan in ("丙", "辛"):
            offset = 6
        elif year_gan in ("丁", "壬"):
            offset = 8
        gan = GAN[(self._index + offset) % 10]
        zhi = ZHI[(self._index + 2) % 12]
        return gan + zhi

    def getXun(self):
        return _xun(self.getGanZhi())

    def getXunKong(self):
        return _xun_kong(self.getGanZhi())


class XiaoYun:
    def __init__(self, da_yun, index, forward):
        self._da_yun = da_yun
        self._bazi = da_yun._bazi
        self._index = index
        self._year = da_yun.getStartYear() + index
        self._age = da_yun.getStartAge() + index
        self._forward = forward

    def getYear(self):
        return self._year

    def getAge(self):
        return self._age

    def getGanZhi(self):
        offset = pair_index(self._bazi.getTime())
        add = self._index + 1
        if self._da_yun.getIndex() > 0:
            add += self._da_yun.getStartAge() - 1
        offset += add if self._forward else -add
        return ganzhi(offset)

    def getXun(self):
        return _xun(self.getGanZhi())

    def getXunKong(self):
        return _xun_kong(self.getGanZhi())


# ------------------------------------------------------------
# 八字反查公历（同 小双排盘 bazi2Solar.bazi2Date）
# ------------------------------------------------------------
def bazi2solar(bazi_text, same_day=True, year_min=1911, year_max=2100):
    """八字反查公历。

    bazi_text：8 个字，如 "丁卯甲辰辛卯丙申"
    same_day：True = 23 点算当日；False = 23 点算次日
    返回：["yyyy-MM-dd HH:00", ...]
    """
    text = "".join(str(bazi_text or "").split())
    if len(text) < 8:
        return []
    year_gz, month_gz, day_gz, time_gz = text[0:2], text[2:4], text[4:6], text[6:8]
    try:
        time_index = ZHI.index(time_gz[1])
        day_index = pair_index(day_gz)
        month_index = MONTH_ZHI_ORDER.index(month_gz[1])
        year_index = pair_index(year_gz)
    except Exception:
        return []

    # 原算法：t == 1 时 23 点算当日 → lunar 的 sect 2
    sect = 2 if same_day else 1
    s = year_index - 36
    if s < 0:
        s += 60

    zone = ZoneInfo("Asia/Shanghai")
    results = []
    for g in range(4):
        u = 1900 + s + 60 * g
        if u >= year_max or u < year_min:
            continue
        lower = jie_by_month_index(u, month_index)
        upper = jie_by_month_index_next(u, month_index)
        if lower is None or upper is None:
            continue
        lower_local = lower.astimezone(zone)
        upper_local = upper.astimezone(zone)
        probe = LunarBazi(
            datetime(lower_local.year, lower_local.month, lower_local.day, lower_local.hour),
            timezone_info=zone,
            sect=sect,
        )
        z = day_index - pair_index(probe.getDay())
        if z < 0:
            z += 60
        if lower_local.hour == 23:
            z += 1
        h = lower_local + timedelta(days=z)
        hour_value = 23 if time_index == 0 else 1 + 2 * (time_index - 1)
        h = h.replace(hour=hour_value, minute=0, second=0, microsecond=0)
        if sect != 2 and h.hour == 23:
            h = h - timedelta(days=1)
        if h >= upper_local:
            continue
        check = LunarBazi(
            datetime(h.year, h.month, h.day, h.hour),
            timezone_info=zone,
            sect=sect,
        )
        if check.toString() == text:
            results.append(h.strftime("%Y-%m-%d %H:00"))
    return results


# ------------------------------------------------------------
# 与 App 对接的 Chart
# ------------------------------------------------------------
@dataclass
class Chart:
    birth: datetime
    longitude: float
    sex: str
    true_solar: datetime
    year: Pillar
    month: Pillar
    day: Pillar
    hour: Pillar
    fetal: str
    life_palace: str
    dayun: list
    wuxing: dict
    warnings: list
    solar_mode: str = "mean"
    # 新增
    tai_xi: str = ""
    shen_gong: str = ""
    tai_yuan_na_yin: str = ""
    tai_xi_na_yin: str = ""
    ming_gong_na_yin: str = ""
    shen_gong_na_yin: str = ""
    qiyun_start: datetime = None
    qiyun_age: int = 0
    qiyun_year: int = 0
    qiyun_month: int = 0
    qiyun_day: int = 0
    qiyun_hour: int = 0
    dayun_detail: list = field(default_factory=list)
    xiaoyun: list = field(default_factory=list)
    liunian: list = field(default_factory=list)
    bazi: object = None


def build_chart(birth, longitude, sex, latitude=None, timezone_info=None,
                ephemeris_path=None, solar_mode="mean", sect=2):
    """与 paipan.build_chart 同签名的排盘入口（内部改用 lunar 口径）。"""
    from .astronomy.solar_time import calc_true_solar_time

    if not isinstance(birth, datetime):
        raise TypeError("birth 必须是 datetime 对象。")
    if sex not in ("男", "女"):
        raise ValueError('性别必须填写“男”或“女”。')
    zone = _resolve_tz(timezone_info)

    local_birth = birth.replace(tzinfo=None) if birth.tzinfo else birth
    aware = local_birth.replace(tzinfo=zone, fold=0)
    tst = calc_true_solar_time(
        local_datetime=aware,
        longitude=float(longitude),
        latitude=float(latitude) if latitude is not None else 0.0,
        ephemeris_path=ephemeris_path,
        mode=solar_mode,
    )

    bazi = LunarBazi(
        local_birth,
        timezone_info=zone,
        sect=sect,
        hour_override=tst,
    )
    pillars = bazi.pillars()
    year, month, day, hour = pillars

    warnings = []
    try:
        diff = abs((aware.astimezone(UTC) - bazi._li_chun).total_seconds())
        if diff < 3600:
            warnings.append("出生时间接近立春交界，请复核节气时刻及当地时区。")
    except Exception:
        pass
    if local_birth.hour in (0, 1, 2, 23) or tst.hour in (0, 1, 2, 23):
        warnings.append("出生时刻接近子丑交界，请复核真太阳时与换日口径。")

    # 五行统计（四柱八字）
    wuxing = {}
    for item in (year, month, day, hour):
        for element in (ELEMENT[item.gan], ELEMENT[item.zhi]):
            wuxing[element] = wuxing.get(element, 0) + 1

    yun = bazi.getYun(1 if sex == "男" else 0, sect=1)
    start_solar = yun.getStartSolar()
    dayun = []
    for idx in range(1, 9):
        d = yun.getDaYun(10)[idx]
        dayun.append({
            "序": idx,
            "干支": d.getGanZhi(),
            "起运岁": d.getStartAge(),
            "顺逆": "顺" if yun.isForward() else "逆",
            "大运重支": d.getGanZhi()[1] if d.getGanZhi() else "",
            "start_year": d.getStartYear(),
            "end_year": d.getEndYear(),
            "start_age": d.getStartAge(),
            "end_age": d.getEndAge(),
            "xun": d.getXun(),
            "xun_kong": d.getXunKong(),
        })

    first = yun.getDaYun(1)[0]
    xiaoyun = []
    for i in range(0, 10):
        xy = first.getXiaoYun(10)[i] if i < len(first.getXiaoYun(10)) else None
        if xy is None:
            break
        xiaoyun.append({
            "year": xy.getYear(),
            "age": xy.getAge(),
            "干支": xy.getGanZhi(),
            "xun": xy.getXun(),
            "xun_kong": xy.getXunKong(),
        })

    liunian = []
    for year_item in yun.getDaYun(10)[1].getLiuNian(10):
        liunian.append({
            "year": year_item.getYear(),
            "age": year_item.getAge(),
            "干支": year_item.getGanZhi(),
            "xun": year_item.getXun(),
            "xun_kong": year_item.getXunKong(),
            "liuyue": [
                {
                    "month": m.getMonthInChinese(),
                    "干支": m.getGanZhi(),
                }
                for m in year_item.getLiuYue()
            ],
        })

    return Chart(
        birth=local_birth,
        longitude=float(longitude),
        sex=sex,
        true_solar=tst,
        year=year,
        month=month,
        day=day,
        hour=hour,
        fetal=bazi.getTaiYuan(),
        life_palace=bazi.getMingGong(),
        dayun=dayun,
        wuxing=wuxing,
        warnings=warnings,
        solar_mode=solar_mode,
        tai_xi=bazi.getTaiXi(),
        shen_gong=bazi.getShenGong(),
        tai_yuan_na_yin=bazi.getTaiYuanNaYin(),
        tai_xi_na_yin=bazi.getTaiXiNaYin(),
        ming_gong_na_yin=bazi.getMingGongNaYin(),
        shen_gong_na_yin=bazi.getShenGongNaYin(),
        qiyun_start=start_solar,
        qiyun_age=yun.getDaYun(10)[1].getStartAge(),
        qiyun_year=yun.getStartSolarYear(),
        qiyun_month=yun.getStartSolarMonth(),
        qiyun_day=yun.getStartDay(),
        qiyun_hour=yun.getStartHour(),
        dayun_detail=dayun,
        xiaoyun=xiaoyun,
        liunian=liunian,
        bazi=bazi,
    )
