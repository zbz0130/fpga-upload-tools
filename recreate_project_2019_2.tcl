###############################################################################
# recreate_project_2019_2.tcl
#
# 用途: 在 Vivado 2019.2 中重建 digital-design-grp-01 项目
# 原因: 原 .xpr 用 Vivado v2024.2 创建，2019.2 无法直接打开
#
# 修复了 IP 核问题:
#   - 2019.2 读不了 2024.2 格式的 .xci (JSON vs XML)
#   - 改用 create_ip 命令在 2019.2 中从零重建 IP 核
#   - 自动生成 IP 输出产物，省去手动操作
#
# 使用方法:
#   Open Vivado 2019.2 -> Tcl Console:
#     cd D:/C++/code1/digital_design/digital-design-grp-01
#     source tools/recreate_project_2019_2.tcl
#
# 项目会建在 D:/C++/code1/digital_design/vivado_grp01/grp01_build/grp01_build.xpr
###############################################################################

set script_dir [file dirname [file normalize [info script]]]
set project_dir [file dirname $script_dir]
set project_parent_dir [file dirname $project_dir]
set project_name "grp01_build"
set part_name "xc7a200tfbg484-2"

puts "============================================"
puts "Git 仓库目录:   $project_dir"
puts "Vivado 项目目录: [file join $project_parent_dir $project_name]"
puts "器件:           $part_name"
puts "============================================"

# ============================================================================
# 1. 在外层创建项目（避免与 git 仓库文件冲突）
# ============================================================================
set vivado_build_dir [file join $project_parent_dir $project_name]
file mkdir $vivado_build_dir

create_project -force $project_name $vivado_build_dir -part $part_name

# 设置项目属性
set_property "default_lib" "xil_defaultlib" [current_project]
set_property "simulator_language" "Mixed" [current_project]
set_property "target_language" "Verilog" [current_project]

# ============================================================================
# 2. 添加 IP 仓库路径（rgb2dvi 自定义 IP）
# ============================================================================
set ip_repo_path [file join $project_dir "ip_repo"]
if {[file exists $ip_repo_path]} {
    set_property "ip_repo_paths" [list $ip_repo_path] [current_project]
    puts "IP 仓库已添加: $ip_repo_path"
}
update_ip_catalog -rebuild

# ============================================================================
# 3. 用 create_ip 创建 ip_pll（Clock Wizard）
# ============================================================================
# 原始参数: input 100 MHz, MMCM, 单输出 50 MHz, BUFG驱动
puts ""
puts "--- 正在创建 ip_pll (Clock Wizard: 100 MHz -> 50 MHz MMCM) ---"

create_ip -name clk_wiz -vendor xilinx.com -library ip -version 6.0 -module_name ip_pll

set_property -dict [list \
    CONFIG.PRIMITIVE {MMCM} \
    CONFIG.PRIM_IN_FREQ {100.000} \
    CONFIG.CLKIN1_JITTER_PS {100.0} \
    CONFIG.CLKOUT1_USED {true} \
    CONFIG.CLKOUT1_REQUESTED_OUT_FREQ {50.000} \
    CONFIG.CLKOUT1_DRIVES {BUFG} \
    CONFIG.CLKOUT2_USED {false} \
    CONFIG.CLKOUT3_USED {false} \
    CONFIG.CLKOUT4_USED {false} \
    CONFIG.CLKOUT5_USED {false} \
    CONFIG.CLKOUT6_USED {false} \
    CONFIG.CLKOUT7_USED {false} \
    CONFIG.NUM_OUT_CLKS {1} \
    CONFIG.USE_DYN_RECONFIG {false} \
    CONFIG.FEEDBACK_SOURCE {FDBK_AUTO} \
    CONFIG.PRIMITIVE_SOURCE {Single_ended_clock_capable_pin} \
    CONFIG.USE_PHASE_ALIGNMENT {true} \
    CONFIG.RESET_TYPE {ACTIVE_HIGH} \
    CONFIG.RESET_PORT {reset} \
    CONFIG.LOCKED_PORT {locked} \
    CONFIG.CLK_OUT1_PORT {clk_out1} \
] [get_ips ip_pll]

puts "ip_pll 创建完成"

# ============================================================================
# 4. 用 create_ip 创建 ip_rgb2dvi（Digilent rgb2dvi IP）
# ============================================================================
puts ""
puts "--- 正在创建 ip_rgb2dvi ---"

create_ip -name rgb2dvi -vendor digilentinc.com -library ip -version 1.4 -module_name ip_rgb2dvi

set_property -dict [list \
    CONFIG.kRstActiveHigh {true} \
    CONFIG.kClkPrimitive {PLL} \
    CONFIG.kGenerateSerialClk {true} \
    CONFIG.kClkRange {3} \
    CONFIG.kD0Swap {false} \
    CONFIG.kD1Swap {false} \
    CONFIG.kD2Swap {false} \
    CONFIG.kClkSwap {false} \
] [get_ips ip_rgb2dvi]

puts "ip_rgb2dvi 创建完成"

# ============================================================================
# 5. 生成 IP 输出产物（Generate Output Products）
# ============================================================================
puts ""
puts "--- 正在生成 IP 输出产物，请等待... ---"
generate_target all [get_ips ip_pll]
generate_target all [get_ips ip_rgb2dvi]
puts "IP 输出产物生成完成"

# ============================================================================
# 6. 添加设计源文件（SystemVerilog + .mem 权重）
# ============================================================================
puts ""
puts "--- 正在添加设计源文件 ---"
set srcs_dir [file join $project_dir "project-template-xilinx.srcs" "sources_1"]
set files_sources [list]

set sv_sources [list \
    "new/adaptive_threshold_15x15.sv" \
    "new/binary_frame_buffer.sv" \
    "new/block_background_norm.sv" \
    "new/bnn_classifier.sv" \
    "new/cam_async_fifo.sv" \
    "new/char_normalizer.sv" \
    "new/char_segmenter.sv" \
    "new/doc_postprocess_top.sv" \
    "new/dpy_scan.sv" \
    "new/frame_reader.sv" \
    "new/img_uart_loader.sv" \
    "new/int8_cnn_classifier.sv" \
    "new/led_scan.sv" \
    "new/line_grouping.sv" \
    "new/mod_top.sv" \
    "new/morph_close_3x3.sv" \
    "new/morphology_3x3.sv" \
    "new/ocr_lite_az.sv" \
    "new/ocr_uart_reporter.sv" \
    "new/ov5640_dvp_rgb565.sv" \
    "new/ov5640_sccb_init.sv" \
    "new/ov7670_dvp_rgb565.sv" \
    "new/ov7670_sccb_init.sv" \
    "new/ps2_keyboard_roi_ctrl.sv" \
    "new/ps2_mouse_tracker.sv" \
    "new/rgb565_to_gray.sv" \
    "new/rle_ccl_lite.sv" \
    "new/rle_extractor.sv" \
    "new/sauvola_threshold.sv" \
    "new/top_photo_ocr.sv" \
    "new/uart_rx.sv" \
    "new/uart_tx.sv" \
    "new/video.sv" \
]

set mem_sources [list \
    "new/weights/cnn_conv1_bias.mem" \
    "new/weights/cnn_conv1_weights.mem" \
    "new/weights/cnn_conv2_bias.mem" \
    "new/weights/cnn_conv2_weights.mem" \
    "new/weights/cnn_fc1_bias.mem" \
    "new/weights/cnn_fc1_weights.mem" \
    "new/weights/cnn_fc2_bias.mem" \
    "new/weights/cnn_fc2_weights.mem" \
]

foreach f [concat $sv_sources $mem_sources] {
    set full_path [file join $srcs_dir $f]
    if {[file exists $full_path]} {
        lappend files_sources $full_path
    } else {
        puts "警告: 设计文件不存在 - $full_path"
    }
}

if {[llength $files_sources] > 0} {
    add_files -fileset [get_filesets sources_1] -norecurse $files_sources
    puts "已添加 [llength $files_sources] 个设计源文件"
}

set_property "top" "mod_top" [get_filesets sources_1]
puts "顶层模块: mod_top"

# ============================================================================
# 7. 添加约束文件
# ============================================================================
set constrs_dir [file join $project_dir "project-template-xilinx.srcs" "constrs_1"]
set io_xdc [file join $constrs_dir "new" "io.xdc"]
if {[file exists $io_xdc]} {
    add_files -fileset [get_filesets constrs_1] -norecurse $io_xdc
    puts "约束文件已添加"
}

# ============================================================================
# 8. 添加仿真文件
# ============================================================================
puts ""
puts "--- 正在添加仿真文件 ---"
set sim_dir [file join $project_dir "project-template-xilinx.srcs" "sim_1"]
set files_sim [list]

set tb_v [file join $sim_dir "new" "mod_top_tb.v"]
if {[file exists $tb_v]} { lappend files_sim $tb_v }

set sv_tb_sources [list \
    "new/adaptive_threshold_15x15_tb.sv" \
    "new/char_normalizer_tb.sv" \
    "new/char_segmenter_tb.sv" \
    "new/doc_postprocess_image_tb.sv" \
    "new/doc_postprocess_sram_path_tb.sv" \
    "new/doc_postprocess_tb.sv" \
    "new/int8_cnn_classifier_tb.sv" \
    "new/int8_cnn_image_tb.sv" \
]

foreach f $sv_tb_sources {
    set full_path [file join $sim_dir $f]
    if {[file exists $full_path]} { lappend files_sim $full_path }
}

set mem_sim_sources [list \
    "new/mem/cnn_image_inputs.mem" \
    "new/mem/cnn_test_expected_classes.mem" \
    "new/mem/cnn_test_inputs.mem" \
    "new/mem/doc_image_rgb565.mem" \
]

foreach f $mem_sim_sources {
    set full_path [file join $sim_dir $f]
    if {[file exists $full_path]} { lappend files_sim $full_path }
}

if {[llength $files_sim] > 0} {
    add_files -fileset [get_filesets sim_1] -norecurse $files_sim
    puts "已添加 [llength $files_sim] 个仿真文件"
}

if {[file exists $tb_v]} {
    set_property "top" "mod_top_tb" [get_filesets sim_1]
    set_property "top_lib" "xil_defaultlib" [get_filesets sim_1]
}

set_property -name {xsim.verilog.define} -value {{SIMULATION=1}} -objects [get_filesets sim_1]

# ============================================================================
# 9. 保存项目
# ============================================================================
save_project_as ${project_name} -force

puts ""
puts "============================================"
puts "✅ 项目已创建成功!"
puts "============================================"
puts ""
puts "项目 xpr 路径:"
puts "  $vivado_build_dir/$project_name/$project_name.xpr"
puts ""
puts "现在直接用 Vivado 2019.2 打开上面的 xpr，"
puts "在 IP Status 中两个 IP 应该已经是 up-to-date 状态。"
puts "可以直接 Run Synthesis 了！"
puts ""
puts "============================================"
