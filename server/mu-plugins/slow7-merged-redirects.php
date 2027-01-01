<?php
/**
 * Slow7 — 합친 글의 옛 주소를 남긴 글로 301.
 *
 * 설치: wp-content/mu-plugins/ 에 두면 자동 활성화.
 *
 * ── 왜 필요한가 ───────────────────────────────────────────────
 * 토픽 재사용 버그(최근 30건만 피함)로 같은 주제의 글이 두 번 발행됐다.
 * 애드센스·구글이 "대량 생성 콘텐츠"로 보기 가장 쉬운 형태라, 쌍마다
 * 출처를 갖춘 예전 글만 남기고 나중 글은 비공개(draft)로 돌렸다.
 * 나중 글로 들어오는 링크(검색 결과, 다른 글의 관련 글 목록)는
 * 404 대신 남긴 글로 보낸다.
 *
 * 맵: 비공개로 돌린 글 ID => 남긴 글 ID  (scripts/site_cleanup.py 의 DUPLICATES 와 같아야 함)
 */

if (!defined('ABSPATH')) {
    exit;
}

const SLOW7_MERGED = [
    250 => 65,  // 주간 루틴 (107 이 2027-01 에 65 로 합쳐짐)
    246 => 111, // 쿨다운 3분
    242 => 79,  // 공복 vs 식후
    238 => 62,  // 슬로우조깅 vs 걷기
    233 => 99,  // 신발
    225 => 123, // BDNF (30 이 2027-01 에 123 으로 합쳐짐)
    // ── 2027-01 전면 개편: 겹치는 글 27편을 남긴 글로 합침 (overhaul/merge_map.json 과 같아야 함)
    11 => 136, // slow-jogging-short-stride-rhythm
    25 => 502, // slow-jogging-injury-prevention-knees
    30 => 123, // slow-jogging-bdnf-brain-health
    74 => 518, // slow-jogging-with-friends-social-effect
    91 => 514, // slow-jogging-vs-swimming-diet-comparison
    95 => 39, // slow-jogging-arm-swing-90-degree
    103 => 83, // slow-jogging-telomere-anti-aging
    107 => 65, // weekly-slow-jogging-routine-schedule
    119 => 208, // rainy-day-slow-jogging-30min-motivation
    127 => 136, // slow-jogging-uphill-cadence-stride
    149 => 49, // slow-jogging-talk-test-intensity
    153 => 173, // slow-jogging-3min-habit-start
    178 => 173, // slow-jogging-week1-20min-niceniko-pace
    182 => 173, // slow-jogging-week1-final-check
    191 => 186, // slow-jogging-week2-landing-posture
    195 => 186, // slow-jogging-week2-boredom-tips
    203 => 199, // slow-jogging-week3-plateau-real-cause
    212 => 199, // slow-jogging-week4-40min-pace
    216 => 199, // slow-jogging-4week-before-after-check
    229 => 518, // slow-jogging-mindset-speed-ego
    314 => 518, // slow-jogging-motivation-plateau
    369 => 49, // slow-jogging-vo2max-zone2
    445 => 514, // slow-jogging-vs-jump-rope-comparison
    449 => 453, // slow-jogging-gut-health-constipation
    475 => 514, // slow-jogging-vs-stair-climbing-comparison
    498 => 123, // slow-jogging-cortisol-stress-hormone
    506 => 373, // slow-jogging-8week-plan-60s
];

add_action('template_redirect', function () {
    if (!is_404()) {
        return;
    }
    $path = trim((string) parse_url($_SERVER['REQUEST_URI'] ?? '', PHP_URL_PATH), '/');
    $slug = sanitize_title(basename(urldecode($path)));
    if ($slug === '') {
        return;
    }
    global $wpdb;
    $id = (int) $wpdb->get_var($wpdb->prepare(
        "SELECT ID FROM {$wpdb->posts} WHERE post_type = 'post' AND post_name = %s LIMIT 1",
        $slug
    ));
    // ?p=250 처럼 ID 로 들어온 옛 링크
    if (!$id && isset($_GET['p'])) {
        $id = (int) $_GET['p'];
    }
    if ($id && isset(SLOW7_MERGED[$id]) && get_post_status(SLOW7_MERGED[$id]) === 'publish') {
        wp_safe_redirect(get_permalink(SLOW7_MERGED[$id]), 301);
        exit;
    }
});
