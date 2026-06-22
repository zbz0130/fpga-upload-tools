read_verilog -sv project-template-xilinx.srcs/sources_1/new/adaptive_threshold_15x15.sv
synth_design -top adaptive_threshold_15x15 -part xc7a200tfbg484-2
create_clock -period 20.000 -name clk_50m [get_ports clk]
report_timing_summary -delay_type max -max_paths 5
report_utilization -hierarchical
