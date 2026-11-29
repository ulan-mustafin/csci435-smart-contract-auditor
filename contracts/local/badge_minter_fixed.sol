pragma solidity ^0.8.20;

interface IMintReceiver {
    function onMint(address minter, uint256 tokenId) external returns (bytes4);
}

contract BadgeMinter {
    uint256 public constant MAX_PER_WALLET = 1;
    uint256 public nextId;
    mapping(uint256 => address) public ownerOf;
    mapping(address => uint256) public mintedBy;

    function mint() external {
        require(mintedBy[msg.sender] < MAX_PER_WALLET, "limit reached");
        mintedBy[msg.sender] += 1;
        uint256 id = nextId;
        nextId = id + 1;
        ownerOf[id] = msg.sender;
        if (msg.sender.code.length > 0) {
            bytes4 answer = IMintReceiver(msg.sender).onMint(msg.sender, id);
            require(answer == IMintReceiver.onMint.selector, "receiver rejected");
        }
    }
}
