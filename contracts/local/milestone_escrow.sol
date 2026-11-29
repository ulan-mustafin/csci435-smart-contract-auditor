pragma solidity ^0.8.20;

contract MilestoneEscrow {
    address public client;
    address public contractor;
    uint256 public milestoneCount;
    mapping(uint256 => uint256) public amountOf;
    mapping(uint256 => bool) public approved;
    mapping(uint256 => bool) public paid;

    constructor(address contractor_) payable {
        client = msg.sender;
        contractor = contractor_;
    }

    function addMilestone(uint256 amount) external {
        require(msg.sender == client, "not client");
        amountOf[milestoneCount] = amount;
        milestoneCount += 1;
    }

    function approve(uint256 id) external {
        require(msg.sender == client, "not client");
        approved[id] = true;
    }

    function claim(uint256 id) external {
        require(msg.sender == contractor, "not contractor");
        require(approved[id] && !paid[id], "not payable");
        (bool ok, ) = contractor.call{value: amountOf[id]}("");
        require(ok, "send failed");
        paid[id] = true;
    }
}
